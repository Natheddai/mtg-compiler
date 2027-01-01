// One general player: it plays the steps of a script in a real game on the engine and checks what changed.
// Public members of MtgEngine.dll only; the seed search makes each game the same on every run.
using System;
using System.Collections.Generic;
using System.Collections.Immutable;
using System.IO;
using System.Linq;
using System.Text.Json;
using MtgEngine;

var doc = JsonDocument.Parse(File.ReadAllText(args[0])).RootElement;
CardDatabase db;
try
{
    db = CardDatabase.FromJson(JsonSerializer.Serialize(new
    {
        schemaVersion = doc.GetProperty("schemaVersion").GetString(),
        cards = doc.GetProperty("cards"),
    }));
}
catch (Exception ex)
{
    Console.WriteLine("NOLOAD " + ex.Message);
    return 2;
}
int failed = 0;
foreach (var script in doc.GetProperty("scripts").EnumerateArray())
{
    var name = script.GetProperty("name").GetString()!;
    try
    {
        var seed = new Game(db, script).Run();
        Console.WriteLine($"PASS {name} (seed {seed})");
    }
    catch (Exception ex)
    {
        failed++;
        Console.WriteLine($"FAIL {name}: {ex.Message}");
    }
}
return failed == 0 ? 0 : 1;

sealed class Retry : Exception;

sealed class Game(CardDatabase db, JsonElement script)
{
    private GameEngine engine = null!;
    private readonly Queue<JsonElement> answers = new();
    private readonly List<string> asked = [];
    private List<string> costOffered = [];
    private List<JsonElement> targets = [];
    private int step;

    public ulong Run()
    {
        var seats = script.GetProperty("seats").EnumerateArray().ToList();
        var hands = seats.Select(s => Strings(s.GetProperty("hand"))).ToList();
        var decks = seats.Select((s, i) =>
        {
            var deck = new List<string>(hands[i]);
            var rest = s.TryGetProperty("library", out var l) ? Strings(l) : [];
            deck.AddRange(rest);
            while (deck.Count < Math.Max(hands[i].Count + 8, 15)) deck.Add("wastes");
            return deck;
        }).ToList();
        for (ulong seed = 1; seed < 200_000; seed++)
        {
            engine = GameEngine.NewGame(new NewGameOptions
            {
                PlayerCount = seats.Count, Decklists = decks, Seed = seed, PlayerNames = [.. "ABCD".Take(seats.Count).Select(x => x.ToString())], Cards = db, StartingLife = 40,
                CommandZone = script.TryGetProperty("commandZone", out var cz) ? cz.EnumerateArray().Select(Strings).ToList() : null,
                CommanderDefIds = script.TryGetProperty("commanders", out var cm) ? Strings(cm) : null,
            });
            if (!hands.Select((h, i) => Holds(i, h)).All(x => x)) continue;
            while (engine.Pending is MulliganRequest m) Send(new MulliganResponse(m.RequestId, m.PlayerIndex, true));
            if (engine.Status.ActivePlayer != 0) continue;
            answers.Clear();
            asked.Clear();
            costOffered = [];
            step = 0;
            try
            {
                To(0, TurnStep.Main1);
                foreach (var s in script.GetProperty("steps").EnumerateArray())
                {
                    step++;
                    try { Do(s); }
                    catch (Exception ex) when (ex is not Retry)
                    {
                        if (Environment.GetEnvironmentVariable("CARD_PLAY_LOG") != null)
                            foreach (var e in engine.Log.TakeLast(30)) Console.WriteLine("    " + e);
                        throw new Exception($"step {step} {s.GetRawText()}: {ex.Message}");
                    }
                }
            }
            catch (Retry) { continue; }
            var replay = engine.VerifyReplay();
            if (!replay.Equal) throw new Exception("replay differs: " + replay.FirstDifference);
            return seed;
        }
        throw new Exception("no seed gives the opening hands and the rolls the script asks for");
    }

    private bool Holds(int seat, List<string> wanted)
    {
        var have = engine.ViewFor(seat).Self.Hand.Select(c => c.DefinitionId).ToList();
        return wanted.All(have.Remove);
    }

    private static List<string> Strings(JsonElement e) => e.EnumerateArray().Select(x => x.GetString()!).ToList();

    private void Send(DecisionResponse r)
    {
        var res = engine.SubmitDecision(r);
        if (!res.Ok) throw new Exception($"rejected {r.GetType().Name}: {res.Rejection?.Reason}");
    }

    private JsonElement? Answer(string key)
    {
        if (answers.Count == 0 || !answers.Peek().TryGetProperty(key, out var v)) return null;
        answers.Dequeue();
        return v;
    }

    // ---------------------------------------------------------------- steps
    private void Do(JsonElement s)
    {
        var verb = s[0].GetString();
        switch (verb)
        {
            case "play": Act(s[1].GetInt32(), PriorityActionType.PlayLand, s[2].GetString()!, 0); break;
            case "cast":
                targets = s.GetArrayLength() > 3 ? s[3].EnumerateArray().ToList() : [];
                Act(s[1].GetInt32(), PriorityActionType.CastSpell, s[2].GetString()!, 0);
                Settle();
                break;
            case "castable":   // ["castable", seat, card, "CastSpell" | "PlayLand", true|false]: offered now, and payable
                {
                    var req = Priority(s[1].GetInt32());
                    var type = Enum.Parse<PriorityActionType>(s[3].GetString()!);
                    bool found = req.Available.Any(a => a.DefinitionId == s[2].GetString() && a.Type == type && a.Payable);
                    Expect(found == s[4].GetBoolean(), $"{type} {s[2]}: expected {s[4]}, got {found}");
                    break;
                }
            case "targetable":   // ["targetable", seat, spell, target, true|false]: what the spell may be aimed at; then taken back
                {
                    int seat = s[1].GetInt32();
                    var req = Priority(seat);
                    var cast = req.Available.FirstOrDefault(a => a.DefinitionId == s[2].GetString() && a.Type == PriorityActionType.CastSpell);
                    bool found = false;
                    if (cast != null)
                    {
                        Send(new PriorityActionResponse(req.RequestId, seat, cast.Type, cast.CardObjectId, 0));
                        while (engine.Pending is ChooseXRequest or ChooseModesRequest or ManaSourcesRequest or AlternativeCostRequest) Default();
                        var ask = engine.Pending as TargetSelectionRequest ?? throw new Exception($"{s[2]} asks for no target");
                        var want = Aim(s[3]);
                        found = ask.Options.Any(o => o.Type == want.Type && o.Id == want.Id);
                        Send(new CancelResponse(ask.RequestId, seat));
                    }
                    Expect(found == s[4].GetBoolean(), $"{s[2]} may target {s[3]}: expected {s[4]}, got {found}");
                    break;
                }
            case "exilePlayable":   // ["exilePlayable", seat, card, "CastSpell" | "PlayLand", true|false]: from exile
                {
                    var req = Priority(s[1].GetInt32());
                    var type = Enum.Parse<PriorityActionType>(s[3].GetString()!);
                    var exiled = engine.ViewFor(0).Exile.Select(c => c.ObjectId).ToHashSet();
                    bool found = req.Available.Any(a => a.DefinitionId == s[2].GetString() && a.Type == type && a.Payable
                        && exiled.Contains(a.CardObjectId));
                    Expect(found == s[4].GetBoolean(), $"{type} {s[2]} from exile: expected {s[4]}, got {found}");
                    break;
                }
            case "fromExile":   // ["fromExile", seat, card, "CastSpell" | "PlayLand"]: play that card out of exile
                {
                    var req = Priority(s[1].GetInt32());
                    var type = Enum.Parse<PriorityActionType>(s[3].GetString()!);
                    var exiled = engine.ViewFor(0).Exile.Select(c => c.ObjectId).ToHashSet();
                    var a = req.Available.First(x => x.DefinitionId == s[2].GetString() && x.Type == type && exiled.Contains(x.CardObjectId));
                    Send(new PriorityActionResponse(req.RequestId, req.PlayerIndex, type, a.CardObjectId, 0));
                    Settle();
                    break;
                }
            case "topPlayable":   // ["topPlayable", seat, "CastSpell" | "PlayLand", true|false]: the top card itself, offered now
                {
                    var req = Priority(s[1].GetInt32());
                    var type = Enum.Parse<PriorityActionType>(s[2].GetString()!);
                    var top = engine.ViewFor(s[1].GetInt32()).Self.LibraryTop ?? throw new Exception("no top card is seen");
                    bool found = req.Available.Any(a => a.CardObjectId == top.ObjectId && a.Type == type && a.Payable);
                    Expect(found == s[3].GetBoolean(), $"{type} of the top card: expected {s[3]}, got {found}");
                    break;
                }
            case "offersMana":   // ["offersMana", seat, card, true|false]: a mana ability that makes something
                {
                    var req = Priority(s[1].GetInt32());
                    bool found = req.Available.Any(a => a.DefinitionId == s[2].GetString() && a.IsManaAbility);
                    Expect(found == s[3].GetBoolean(), $"{s[2]} mana ability: expected {s[3]}, got {found}");
                    break;
                }
            case "mustBlock":   // ["mustBlock", seat, [blockers], attacker]: no block is refused; exactly these are required
                {
                    var req = Until<DeclareBlockersRequest>(s[1].GetInt32());
                    var want = Strings(s[2]).Order().ToList();
                    var all = engine.ViewFor(0).Battlefield;
                    var required = req.Suggested ?? [];
                    var got = required.Select(b => all.First(x => x.ObjectId == b.BlockerId).DefinitionId).Order().ToList();
                    Expect(got.SequenceEqual(want), $"required blockers [{string.Join(",", got)}], expected [{string.Join(",", want)}]");
                    var a = all.First(x => x.DefinitionId == s[3].GetString() && x.AttackingPlayer != null);
                    Expect(required.All(b => b.AttackerId == a.ObjectId), "a blocker is required elsewhere");
                    if (want.Count > 0)
                        Expect(!engine.SubmitDecision(new DeclareBlockersResponse(req.RequestId, req.PlayerIndex, [])).Ok, "no block is accepted");
                    Send(new DeclareBlockersResponse(req.RequestId, req.PlayerIndex, required));
                    Settle();
                    break;
                }
            case "mana": Act(s[1].GetInt32(), PriorityActionType.ActivateManaAbility, s[2].GetString()!, s[3].GetInt32()); Settle(); break;
            case "ability":   // an activated ability; a plain land's mana ability when the card has no other
                targets = s.GetArrayLength() > 4 ? s[4].EnumerateArray().ToList() : [];
                Act(s[1].GetInt32(), PriorityActionType.ActivateAbility, s[2].GetString()!, s[3].GetInt32());
                Settle();
                break;
            case "offered":   // ["offered", seat, card, ability index, true|false]
                {
                    var req = Priority(s[1].GetInt32());
                    bool found = req.Available.Any(a => a.DefinitionId == s[2].GetString() && a.AbilityIndex == s[3].GetInt32()
                        && a.Type == PriorityActionType.ActivateAbility);
                    Expect(found == s[4].GetBoolean(), $"offered: expected {s[4]}, got {found}");
                    break;
                }
            case "wantTop":   // ["wantTop", seat, card]: another seed until that seat sees the card on top (a condition, not a result)
                Priority(s[1].GetInt32());
                if (engine.ViewFor(s[1].GetInt32()).Self.LibraryTop?.DefinitionId != s[2].GetString()) throw new Retry();
                break;
            case "resolve": Resolve(); break;
            case "resolveOne": ResolveOne(); break;
            case "resolveTop":   // one item resolves; an ability it puts on the stack stays there, to be answered
                {
                    var before = engine.ViewFor(0).Stack.Select(x => x.StackId).ToList();
                    bool All() => before.All(b => engine.ViewFor(0).Stack.Any(x => x.StackId == b));
                    for (int i = 0; i < 50 && All(); i++) Default();
                    Expect(!All(), "nothing resolved");
                    Settle();
                    break;
                }
            case "to": To(s[1].GetInt32(), Enum.Parse<TurnStep>(s[2].GetString()!)); break;
            case "attack":   // ["attack", seat, [cards], defender, "refused"?]; a defender is a seat or {"card": planeswalker}
                {
                    var req = Until<DeclareAttackersRequest>(s[1].GetInt32());
                    var defenders = s[3].ValueKind == JsonValueKind.Array ? s[3].EnumerateArray().ToList() : [];
                    var list = Strings(s[2]).Select((card, n) => (card, n)).Aggregate(new List<AttackAssignment>(), (acc, one) =>
                    {
                        var p = engine.ViewFor(0).Battlefield.First(x => x.DefinitionId == one.card && x.Controller == req.PlayerIndex
                            && !acc.Any(a => a.AttackerId == x.ObjectId));
                        acc.Add(Attacking(p.ObjectId, defenders.Count > 0 ? defenders[one.n] : s[3]));
                        return acc;
                    });
                    if (s.GetArrayLength() > 4)
                    {
                        var res = engine.SubmitDecision(new DeclareAttackersResponse(req.RequestId, req.PlayerIndex, [.. list]));
                        Expect(!res.Ok, "the attack is accepted");
                        break;
                    }
                    Send(new DeclareAttackersResponse(req.RequestId, req.PlayerIndex, [.. list]));
                    Settle();
                    break;
                }
            case "block":   // ["block", seat, blocker or [blockers], attacker]
                {
                    var req = Until<DeclareBlockersRequest>(s[1].GetInt32());
                    var a = engine.ViewFor(0).Battlefield.First(x => x.DefinitionId == s[3].GetString() && x.AttackingPlayer != null);
                    var blockers = s[2].ValueKind == JsonValueKind.Array ? Ids(s[2], s[1].GetInt32())
                        : [Perm(s[2].GetString()!, s[1].GetInt32()).ObjectId];
                    Send(new DeclareBlockersResponse(req.RequestId, req.PlayerIndex, [.. blockers.Select(b => new BlockAssignment(b, a.ObjectId))]));
                    Settle();
                    break;
                }
            case "mustAttack":   // ["mustAttack", seat, [cards]]: no attack is refused; attacking with exactly these is accepted
                {
                    var req = Until<DeclareAttackersRequest>(s[1].GetInt32());
                    var other = req.PlayerIndex == 0 ? 1 : 0;
                    Expect(!engine.SubmitDecision(new DeclareAttackersResponse(req.RequestId, req.PlayerIndex, [])).Ok, "no attack is accepted");
                    Send(new DeclareAttackersResponse(req.RequestId, req.PlayerIndex,
                        [.. Ids(s[2], req.PlayerIndex).Select(o => new AttackAssignment(o, other))]));
                    Settle();
                    break;
                }
            case "answer":   // each key is one answer, used in the order the questions come
                foreach (var f in s[1].EnumerateObject())
                    answers.Enqueue(JsonSerializer.SerializeToElement(new Dictionary<string, JsonElement> { [f.Name] = f.Value.Clone() }));
                break;
            case "repeat":   // ["repeat", condition check, [steps]]: the steps until the check holds (at most 60 times)
                for (int i = 0; ; i++)
                {
                    try { Check(s[1]); return; }
                    catch (Exception ex) when (ex is not Retry && i < 60)
                    {
                        foreach (var inner in s[2].EnumerateArray()) Do(inner);
                    }
                }
            case "check": Check(s[1]); break;
            case "roll":   // ["roll", index, min, max]: another seed until that roll is in range (a condition, not a result)
                {
                    var rolls = Rolls();
                    int i = s[1].GetInt32();
                    Expect(rolls.Count > i, $"no roll number {i}: {rolls.Count} dice were rolled");
                    if (rolls[i] < s[2].GetInt32() || rolls[i] > s[3].GetInt32()) throw new Retry();
                    break;
                }
            default: throw new Exception("unknown step " + verb);
        }
    }

    private List<int> Rolls() => engine.Log.OfType<DiceRolledEvent>().SelectMany(e => e.Results).ToList();

    private PriorityActionRequest Priority(int seat)
    {
        for (int i = 0; i < 2000; i++)
        {
            if (engine.Pending is PriorityActionRequest p && p.PlayerIndex == seat) return p;
            if (engine.Pending is PriorityActionRequest q && engine.ViewFor(0).Stack.Length == 0)
            {
                // the other seat holds priority with nothing to respond to: it passes
                Send(new PriorityActionResponse(q.RequestId, q.PlayerIndex, PriorityActionType.Pass));
                continue;
            }
            Default();
        }
        throw new Exception($"seat {seat} never gets priority");
    }

    private void Act(int seat, PriorityActionType type, string card, int index)
    {
        var req = Priority(seat);
        var all = req.Available.Where(a => a.DefinitionId == card && a.AbilityIndex == index
            && (a.Type == type || type == PriorityActionType.ActivateAbility && a.Type == PriorityActionType.ActivateManaAbility))
            .OrderByDescending(a => a.Type == type).ToList();
        if (all.Count == 0)
            throw new Exception($"{type} {card}#{index} is not offered; offered: "
                + string.Join(", ", req.Available.Select(a => $"{a.Type} {a.DefinitionId}#{a.AbilityIndex}")));
        Send(new PriorityActionResponse(req.RequestId, seat, all[0].Type, all[0].CardObjectId, index));
    }

    private AttackAssignment Attacking(int attacker, JsonElement defender)
    {
        if (defender.ValueKind == JsonValueKind.Number) return new AttackAssignment(attacker, defender.GetInt32());
        var walker = Perm(defender.GetProperty("card").GetString()!, null);
        return new AttackAssignment(attacker, walker.Controller) { PlaneswalkerId = walker.ObjectId };
    }

    private Target Aim(JsonElement t)
    {
        if (t.TryGetProperty("player", out var pl)) return new Target(TargetType.Player, pl.GetInt32());
        int? seat = t.TryGetProperty("seat", out var s) ? s.GetInt32() : null;
        if (t.TryGetProperty("grave", out var g))
            return new Target(TargetType.Card, engine.ViewFor(0).Seats[seat ?? 0].Graveyard.First(c => c.DefinitionId == g.GetString()).ObjectId);
        if (t.TryGetProperty("ability", out var ab))   // an ability on the stack, by its source
            return new Target(TargetType.StackItem, engine.ViewFor(0).Stack.First(x => x.DefinitionId == ab.GetString() && x.Kind != StackItemKind.Spell).StackId);
        if (t.TryGetProperty("spell", out var sp))
            return new Target(TargetType.StackItem, engine.ViewFor(0).Stack.First(x => x.DefinitionId == sp.GetString()).StackId);
        return new Target(TargetType.Permanent, Perm(t.GetProperty("card").GetString()!, seat).ObjectId);
    }

    // Object ids of the named permanents of a seat, each a different one.
    private ImmutableArray<int> Ids(JsonElement names, int seat)
    {
        var used = new List<int>();
        foreach (var n in Strings(names))
            used.Add(engine.ViewFor(0).Battlefield.First(x => x.DefinitionId == n && x.Controller == seat && !used.Contains(x.ObjectId)).ObjectId);
        return [.. used];
    }

    // The same for convoke: each creature as one of the engine's options, paying a colour the cost still needs, else generic.
    private static ImmutableArray<int> Convoking(ManaSourcesRequest m, ImmutableArray<int> creatures)
    {
        var options = m.Convoke ?? [];
        var paid = new Dictionary<ManaColor, int>();
        return [.. creatures.Select(o =>
        {
            var mine = Enumerable.Range(0, options.Length).Where(i => options[i].ObjectId == o).ToList();
            if (mine.Count == 0) throw new Exception($"object {o} cannot convoke");
            var colour = mine.FirstOrDefault(i => options[i].Pays is { } c && paid.GetValueOrDefault(c) < m.Cost.ForColor(c), -1);
            if (colour >= 0) paid[options[colour].Pays!.Value] = paid.GetValueOrDefault(options[colour].Pays!.Value) + 1;
            return colour >= 0 ? colour : mine.First(i => options[i].Pays is null);
        })];
    }

    // Answer everything that is not a priority pass, a combat declaration or the end of the game.
    private void Settle()
    {
        for (int i = 0; i < 100 && engine.Pending is not (PriorityActionRequest or DeclareAttackersRequest or DeclareBlockersRequest or null); i++)
            Default();
    }

    private void Resolve()
    {
        for (int i = 0; i < 500; i++)
        {
            Settle();
            if (engine.ViewFor(0).Stack.Length == 0) return;
            Default();
        }
        throw new Exception("the stack never empties");
    }

    private void ResolveOne()
    {
        int before = engine.ViewFor(0).Stack.Length;
        Expect(before > 0, "nothing on the stack");
        for (int i = 0; i < 50 && engine.ViewFor(0).Stack.Length >= before; i++) Default();
        Settle();
    }

    private void To(int active, TurnStep want)
    {
        for (int i = 0; i < 3000; i++)
        {
            if (engine.Status.ActivePlayer == active && engine.Status.Step == want && engine.Pending is PriorityActionRequest p
                && p.PlayerIndex == active && engine.ViewFor(0).Stack.Length == 0) return;
            Default();
        }
        throw new Exception($"never reached {want} of seat {active}; at {engine.Status.Step}");
    }

    private T Until<T>(int seat) where T : DecisionRequest
    {
        for (int i = 0; i < 3000; i++)
        {
            if (engine.Pending is T t && t.PlayerIndex == seat) return t;
            Default();
        }
        throw new Exception($"no {typeof(T).Name} for seat {seat}");
    }

    // ---------------------------------------------------------------- the answer to whatever is asked
    private void Default()
    {
        var req = engine.Pending ?? throw new Exception("the game is over");
        int p = req.PlayerIndex, id = req.RequestId;
        switch (req)
        {
            case PriorityActionRequest: Send(new PriorityActionResponse(id, p, PriorityActionType.Pass)); break;
            case DeclareAttackersRequest: Send(new DeclareAttackersResponse(id, p, [])); break;
            case DeclareBlockersRequest: Send(new DeclareBlockersResponse(id, p, [])); break;
            case DiscardRequest d:   // the filler first, so a scripted card stays in hand
                {
                    var filler = engine.ViewFor(p).Self.Hand.Where(c => c.DefinitionId == "wastes").Select(c => c.ObjectId).ToHashSet();
                    Send(new DiscardResponse(id, p, [.. d.HandCardIds.OrderByDescending(filler.Contains).Take(d.CountToDiscard)]));
                    break;
                }
            case CommanderZoneChoiceRequest: Send(new CommanderZoneChoiceResponse(id, p, false)); break;
            case TargetSelectionRequest t:   // {"targets": [...]}: one answer for each mode that has a target, in printed order
                Send(new TargetSelectionResponse(id, p, Answer("targets") is { } aims ? [.. aims.EnumerateArray().Select(Aim)] : Targets(t.Options)));
                break;
            case AbilityTargetsRequest t: Send(new AbilityTargetsResponse(id, p, Targets(t.Options))); break;
            case OrderBlockersRequest o: Send(new OrderBlockersResponse(id, p, o.BlockerIds)); break;
            case TriggerOrderRequest t: Send(new TriggerOrderResponse(id, p, t.TriggerIds)); break;
            case ReplacementOrderRequest r: Send(new ReplacementOrderResponse(id, p, r.CandidateReplacementIds)); break;
            case OptionalEffectRequest o:
                {
                    asked.Add($"optional seat={p} cost={o.Cost?.Total.ToString() ?? "-"}");
                    Send(new OptionalEffectResponse(id, p, Answer("use")?.GetBoolean() ?? true));
                    break;
                }
            case ChooseCopyTargetsRequest c:   // new targets for a copy, or for the original; none keeps the old ones
                {
                    asked.Add($"newTargets {(c.Original ? "original" : "copy")} {c.CopiedDefinitionId}");
                    Send(new ChooseCopyTargetsResponse(id, p, Answer("newTargets") is { } to ? [.. to.EnumerateArray().Select(Aim)] : []));
                    break;
                }
            case ManaSourcesRequest m:
                {
                    if (Answer("convoke") is { } tapped)   // and "sources": the permanents tapped for mana beside them
                    {
                        // the engine takes the sources as places in its own list of options
                        ImmutableArray<int> sources = Answer("sources") is { } from
                            ? [.. Ids(from, p).Select(o => Enumerable.Range(0, m.Options.Length).First(i => m.Options[i].ObjectId == o))]
                            : [];
                        var res = engine.SubmitDecision(new ManaSourcesResponse(id, p, sources) { Convoke = Convoking(m, Ids(tapped, p)) });
                        if (Answer("refused") is not null)
                        {
                            Expect(!res.Ok, "the payment is accepted");
                            Send(new CancelResponse(id, p));
                        }
                        else Expect(res.Ok, "the payment is refused: " + res.Rejection?.Reason);
                    }
                    else Send(new ManaSourcesResponse(id, p, m.Suggested) { Convoke = m.SuggestedConvoke });
                    break;
                }
            case ChooseXRequest: Send(new ChooseXResponse(id, p, Answer("x")?.GetInt32() ?? 0)); break;
            case GiftRequest g:
                {
                    var to = Answer("gift");
                    Send(new GiftResponse(id, p, to is { ValueKind: JsonValueKind.Number } n ? n.GetInt32() : null));
                    break;
                }
            case ChooseModesRequest m:
                {
                    asked.Add($"modes {m.Least}-{m.Most} {string.Concat(m.Options.Select(o => o.Legal ? "y" : "n"))}");
                    ImmutableArray<int> pick = Answer("modes") is { } want
                        ? [.. want.EnumerateArray().Select(x => x.GetInt32())]
                        : [.. m.Options.Where(o => o.Legal).Take(m.Least).Select(o => o.Index)];
                    var res = engine.SubmitDecision(new ChooseModesResponse(id, p, pick));
                    if (Answer("refused") is not null)
                    {
                        Expect(!res.Ok, "the modes are accepted");
                        Send(new CancelResponse(id, p));
                    }
                    else Expect(res.Ok, "the modes are refused: " + res.Rejection?.Reason);
                    break;
                }
            case ScryRequest y:
                {
                    asked.Add($"scry seat={p} n={y.Cards.Length}");
                    Send(new ScryResponse(id, p, y.Cards, []));
                    break;
                }
            case ProliferateRequest y:   // {"proliferate": [names]}: whose counters grow, of any seat; no answer: none
                {
                    asked.Add($"proliferate seat={p}");
                    var grow = Answer("proliferate") is { } on
                        ? Strings(on).Select(n => engine.ViewFor(p).Battlefield.First(x => x.DefinitionId == n).ObjectId) : [];
                    Send(new ProliferateResponse(id, p, [.. grow], []));
                    break;
                }
            case LibraryLookRequest l:
                {
                    asked.Add($"look seat={p} n={l.Cards.Length}");
                    if (Answer("noTake")?.GetString() is { } not)   // that card is among those looked at and can't be taken
                    {
                        if (!l.CardDefinitions.Contains(not)) throw new Retry();
                        Expect(!l.Cards.Zip(l.CardDefinitions).Any(c => c.Second == not && l.Eligible.Contains(c.First)), $"{not} may be taken");
                    }
                    var want = Answer("take") is { } w ? Strings(w) : [];
                    var left = l.Cards.Zip(l.CardDefinitions).Where(c => l.Eligible.Contains(c.First)).ToList();
                    var take = new List<int>();
                    foreach (var name in want)
                    {
                        int at = left.FindIndex(c => c.Second == name);
                        if (at < 0) throw new Retry();   // a condition on what the library held, not a result
                        take.Add(left[at].First);
                        left.RemoveAt(at);
                    }
                    var to = Answer("to")?.GetString();
                    var where = l.Destinations is { } d ? string.Join("/", d) : "-";
                    asked.Add($"may go: {where}");
                    var response = new LibraryLookResponse(id, p, [.. take], []);
                    Send(to == null ? response : response with { Destination = to });
                    break;
                }
            case AbilityManaPaymentRequest: Send(new AbilityManaPaymentResponse(id, p, 0)); break;
            case AbilityCostChoiceRequest c when answers.Count > 0 && answers.Peek().TryGetProperty("tap", out var tap):
                {
                    answers.Dequeue();
                    var at = Ids(JsonSerializer.SerializeToElement(new[] { tap.GetString() }), p)[0];
                    int pick = Enumerable.Range(0, c.Options.Length).First(i => c.Options[i].Contains(at));
                    Send(new AbilityCostChoiceResponse(id, p, pick));
                    break;
                }
            case AbilityCostChoiceRequest c:   // "cost": what is paid, by name (one of the sets offered); the sets offered are kept
                {
                    var named = engine.ViewFor(p).Battlefield.Select(x => (x.ObjectId, x.DefinitionId))
                        .Concat(engine.ViewFor(p).Self.Hand.Select(x => (x.ObjectId, x.DefinitionId))).ToDictionary(x => x.ObjectId, x => x.DefinitionId);
                    costOffered = [.. c.Options.Select(o => string.Join("+", o.Select(x => named[x]).Order()))];
                    int pick = Answer("cost") is { } paid ? costOffered.IndexOf(string.Join("+", Strings(paid).Order())) : 0;
                    Expect(pick >= 0, $"the cost cannot be paid so; offered: {string.Join(", ", costOffered)}");
                    Send(new AbilityCostChoiceResponse(id, p, pick));
                    break;
                }
            case ManaPaymentRequest m: Send(new ManaPaymentResponse(id, p, Generic(m.Cost, m.Available))); break;
            case ManaChoiceRequest m:
                {
                    int pick = 0;
                    if (m.Combinations is { } combos)
                    {
                        asked.Add($"combinations seat={p} n={combos.Length}");
                        if (Answer("combination") is { } want)
                        {
                            var w = Strings(want);
                            pick = Enumerable.Range(0, combos.Length).First(i => combos[i].Select(c => c.ToString()).SequenceEqual(w));
                        }
                    }
                    else
                    {
                        if (Answer("offers") is { } only)
                            Expect(m.Options.Select(o => o.ToString()).SequenceEqual(Strings(only)), $"offers {string.Join(",", m.Options)}");
                        asked.Add($"color seat={p} amount={m.Amount}");
                        if (Answer("color") is { } c) pick = m.Options.IndexOf(Enum.Parse<ManaColor>(c.GetString()!));
                    }
                    Send(new ManaChoiceResponse(id, p, pick));
                    break;
                }
            case ChooseManaMixRequest m:   // "combination": one color name per mana; all of the first color when not named
                {
                    asked.Add($"mix seat={p} amount={m.Amount} colors={m.Colors.Length}");
                    var want = Answer("combination") is { } w ? Strings(w) : [.. Enumerable.Repeat(m.Colors[0].ToString(), m.Amount)];
                    Send(new ChooseManaMixResponse(id, p, [.. want.GroupBy(c => c)
                        .Select(g => new ManaAmount(Enum.Parse<ManaColor>(g.Key), g.Count()))]));
                    break;
                }
            case EntryChoiceRequest e: Send(new EntryChoiceResponse(id, p, Answer("word")?.GetString() ?? e.Options[0])); break;
            case ChooseWordRequest e: Send(new ChooseWordResponse(id, p, Answer("word")?.GetString() ?? e.Options[0])); break;
            case FreeCastRequest f:   // "free": the card to cast, none when the answer names none; the cards offered are noted
                {
                    asked.Add($"free {string.Join(",", f.Options.Select(o => o.DefinitionId).Order())}");
                    var want = Answer("free")?.GetString();
                    int? at = want == null ? null : f.Options.ToList().FindIndex(o => o.DefinitionId == want);
                    Expect(at != -1, $"{want} is not offered for free");
                    Send(new FreeCastResponse(id, p, at));
                    break;
                }
            case AlternativeCostRequest a:   // "way": the kind of cost chosen; the kinds offered are noted
                {
                    asked.Add($"ways {string.Join(",", a.Options.Select(o => o.Kind + (o.Affordable ? "" : "(no)")))}");
                    var want = Answer("way")?.GetString();
                    int at = want == null ? Enumerable.Range(0, a.Options.Length).First(i => a.Options[i].Affordable)
                        : Enumerable.Range(0, a.Options.Length).First(i => a.Options[i].Kind == want);
                    Send(new AlternativeCostResponse(id, p, at));
                    break;
                }
            case ChooseObjectsRequest c:   // "objects": the permanents chosen, by name; the options offered are noted
                {
                    var all = engine.ViewFor(0).Battlefield;
                    var offered = c.Options.Select(o => all.First(x => x.ObjectId == o).DefinitionId).Order();
                    asked.Add($"choose seat={p} {string.Join(",", offered)}");
                    ImmutableArray<int> pick = Answer("objects") is { } want
                        ? [.. Strings(want).Select(n => c.Options.First(o => all.First(x => x.ObjectId == o).DefinitionId == n))]
                        : [.. c.Options.Take(c.Min ?? c.Count)];
                    Send(new ChooseObjectsResponse(id, p, pick));
                    break;
                }
            case SearchLibraryRequest s:
                asked.Add($"search seat={p}");
                Send(new SearchLibraryResponse(id, p, [.. s.Eligible.Take(s.Max)]));
                break;
            case AttackCostRequest a:
                asked.Add($"attackCost seat={p} cost={a.Cost.Total}");
                if (Answer("pay") is { } pay && !pay.GetBoolean()) Send(new CancelResponse(id, p));
                else Send(new AttackCostResponse(id, p, a.Suggested));
                break;
            default: throw new Exception("no answer for " + req.GetType().Name);
        }
    }

    private ImmutableArray<Target> Targets(ImmutableArray<TargetOption> options)
    {
        if (Answer("targets") is { } given) return [.. given.EnumerateArray().Select(Aim)];   // also none at all
        var chosen = targets.Select(Aim).ToList();
        return chosen.Count > 0 ? [.. chosen] : [new Target(options[0].Type, options[0].Id)];
    }

    // The generic part, from colorless first and then whatever the coloured symbols leave.
    private static Dictionary<ManaColor, int> Generic(ManaCost cost, ManaPool pool)
    {
        var from = new Dictionary<ManaColor, int>();
        int need = cost.Generic;
        foreach (var c in new[] { ManaColor.Colorless, ManaColor.White, ManaColor.Blue, ManaColor.Black, ManaColor.Red, ManaColor.Green })
        {
            int free = Math.Max(0, pool.ForColor(c) - cost.ForColor(c));
            int take = Math.Min(free, need);
            if (take > 0) from[c] = take;
            need -= take;
        }
        return from;
    }

    // ---------------------------------------------------------------- checks
    private PermanentView Perm(string card, int? seat) => engine.ViewFor(0).Battlefield.FirstOrDefault(x => x.DefinitionId == card
        && (seat == null || x.Controller == seat)) ?? throw new Exception($"{card} is not on the battlefield");

    private static void Expect(bool ok, string what) { if (!ok) throw new Exception(what); }

    // A number, or "roll0" (that die), "rolls" (their sum) or "rolls-100" (the sum less a number).
    private int Num(JsonElement v) => v.ValueKind == JsonValueKind.Number ? v.GetInt32()
        : v.GetString() == "rolls" ? Rolls().Sum()
        : v.GetString()!.StartsWith("rolls-") ? Rolls().Sum() - int.Parse(v.GetString()![6..])
        : Rolls()[int.Parse(v.GetString()![4..])];

    private void Same(int got, JsonElement want, string what) => Expect(got == Num(want), $"{what}: expected {Num(want)}, got {got}");

    private void Check(JsonElement c)
    {
        var view = engine.ViewFor(0);
        int seat = c.TryGetProperty("seat", out var s) ? s.GetInt32() : 0;
        var me = view.Seats[seat];
        if (c.TryGetProperty("perm", out var card))
        {
            var p = Perm(card.GetString()!, c.TryGetProperty("seat", out _) ? seat : null);
            foreach (var f in c.EnumerateObject())
                switch (f.Name)
                {
                    case "damage": Same(p.Damage, f.Value, $"{card} damage"); break;
                    case "attachedTo":
                        var host = p.AttachedToObjectId is { } h ? view.Battlefield.First(x => x.ObjectId == h).DefinitionId : "";
                        Expect(host == f.Value.GetString(), $"{card} is attached to \"{host}\"");
                        break;
                    case "tapped": Expect(p.Tapped == f.Value.GetBoolean(), $"{card} tapped: {p.Tapped}"); break;
                    case "power": Same(p.Power ?? -999, f.Value, $"{card} power"); break;
                    case "toughness": Same(p.Toughness ?? -999, f.Value, $"{card} toughness"); break;
                    case "counters": Same(p.PlusOneCounters, f.Value, $"{card} +1/+1 counters"); break;
                    case "named":
                        var n = p.Counters?.FirstOrDefault(x => x.Name == f.Value[0].GetString())?.Count ?? 0;
                        Same(n, f.Value[1], $"{card} {f.Value[0]} counters");
                        break;
                    case "atLeast":
                        var have = p.Counters?.FirstOrDefault(x => x.Name == f.Value[0].GetString())?.Count ?? 0;
                        Expect(have >= f.Value[1].GetInt32(), $"{card} has {have} {f.Value[0]} counters");
                        break;
                    case "loyalty": Same(p.Loyalty ?? -999, f.Value, $"{card} loyalty"); break;
                    case "prepared": Expect((p.Prepared != null) == f.Value.GetBoolean(), $"{card} prepared: {p.Prepared}"); break;
                    case "level": Same(p.Level ?? 1, f.Value, $"{card} level"); break;
                    case "keyword": Expect(p.Keywords.Contains(f.Value.GetString()!), $"{card} has no {f.Value}: {string.Join(",", p.Keywords)}"); break;
                    case "noKeyword": Expect(!p.Keywords.Contains(f.Value.GetString()!), $"{card} has {f.Value}"); break;
                }
        }
        foreach (var f in c.EnumerateObject())
            switch (f.Name)
            {
                case "life": Same(me.Life, f.Value, $"seat {seat} life"); break;
                case "monarch": Same(view.Monarch ?? -1, f.Value, "the monarch"); break;   // -1: nobody
                case "hand": Same(me.HandSize, f.Value, $"seat {seat} hand size"); break;
                case "library": Same(me.LibrarySize, f.Value, $"seat {seat} library size"); break;
                case "stack": Same(view.Stack.Length, f.Value, "stack size"); break;
                case "pool":   // {"Red": 2}: exactly these, nothing else
                    var pool = engine.ViewFor(seat).Self.ManaPool;
                    var want = f.Value.EnumerateObject().ToDictionary(x => Enum.Parse<ManaColor>(x.Name), x => Num(x.Value));
                    foreach (var col in Enum.GetValues<ManaColor>())
                    {
                        int got = pool.ForColor(col) + (pool.Tagged.IsDefault ? 0 : pool.Tagged.Where(x => x.Color == col).Sum(x => x.Count));
                        Expect(got == want.GetValueOrDefault(col), $"seat {seat} pool {col}: {got} ({pool})");
                    }
                    break;
                case "battlefield":   // ["card", count]
                    Same(view.Battlefield.Count(x => x.DefinitionId == f.Value[0].GetString() && x.Controller == seat), f.Value[1],
                        $"{f.Value[0]} on the battlefield");
                    break;
                case "graveyard":
                    Same(me.Graveyard.Count(x => x.DefinitionId == f.Value[0].GetString()), f.Value[1], $"{f.Value[0]} in the graveyard");
                    break;
                case "exile":   // ["card", count]
                    Same(view.Exile.Count(x => x.DefinitionId == f.Value[0].GetString()), f.Value[1], $"{f.Value[0]} in exile");
                    break;
                case "inHand":   // ["card", count]: in that seat's own hand
                    Same(engine.ViewFor(seat).Self.Hand.Count(x => x.DefinitionId == f.Value[0].GetString()), f.Value[1], $"{f.Value[0]} in seat {seat}'s hand");
                    break;
                case "top":   // the library's top card as that seat sees it, "" when it sees none
                    var top = engine.ViewFor(seat).Self.LibraryTop?.DefinitionId ?? "";
                    Expect(top == f.Value.GetString(), $"seat {seat} sees \"{top}\" on top");
                    break;
                case "exileSeenBy":   // [viewer, "card", count]: exiled cards that seat can name
                    Same(engine.ViewFor(f.Value[0].GetInt32()).Exile.Count(x => x.DefinitionId == f.Value[1].GetString()), f.Value[2],
                        $"{f.Value[1]} seen in exile by seat {f.Value[0]}");
                    break;
                case "hexproofPlayer": Expect(me.HexproofThisTurn == f.Value.GetBoolean(), $"seat {seat} hexproof: {me.HexproofThisTurn}"); break;
                case "rolled": Same(Rolls().Count, f.Value, "dice rolled"); break;
                case "added": Same(engine.Log.OfType<DiceRolledEvent>().Last().Added ?? 0, f.Value, "added to the roll"); break;
                case "ignored":   // dice rolled and ignored, none of them above a die that was kept
                    var dice = engine.Log.OfType<DiceRolledEvent>().ToList();
                    Same(dice.Sum(e => e.Ignored?.Length ?? 0), f.Value, "dice ignored");
                    Expect(dice.All(e => e.Ignored is not { Length: > 0 } low || low.Max() <= e.Results.Min()), "a higher die was ignored");
                    break;
                case "costOffered":   // what the last question about a cost offered, each kind of set once
                    var sets = costOffered.Distinct().Order().ToList();
                    Expect(sets.SequenceEqual(Strings(f.Value).Order()), $"offered as a cost [{string.Join("; ", sets)}]");
                    break;
                case "asked":   // the questions asked since the last such check, exactly
                    var list = Strings(f.Value);
                    Expect(asked.SequenceEqual(list), $"asked [{string.Join("; ", asked)}], expected [{string.Join("; ", list)}]");
                    asked.Clear();
                    break;
            }
    }
}
