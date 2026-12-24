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
var db = CardDatabase.FromJson(JsonSerializer.Serialize(new
{
    schemaVersion = doc.GetProperty("schemaVersion").GetString(),
    cards = doc.GetProperty("cards"),
}));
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
                PlayerCount = 2, Decklists = decks, Seed = seed, PlayerNames = ["A", "B"], Cards = db, StartingLife = 40,
            });
            if (!hands.Select((h, i) => Holds(i, h)).All(x => x)) continue;
            while (engine.Pending is MulliganRequest m) Send(new MulliganResponse(m.RequestId, m.PlayerIndex, true));
            if (engine.Status.ActivePlayer != 0) continue;
            answers.Clear();
            asked.Clear();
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
            case "resolve": Resolve(); break;
            case "resolveOne": ResolveOne(); break;
            case "to": To(s[1].GetInt32(), Enum.Parse<TurnStep>(s[2].GetString()!)); break;
            case "attack":   // ["attack", seat, [cards], defender]
                {
                    var req = Until<DeclareAttackersRequest>(s[1].GetInt32());
                    var list = Strings(s[2]).Aggregate(new List<AttackAssignment>(), (acc, card) =>
                    {
                        var p = engine.ViewFor(0).Battlefield.First(x => x.DefinitionId == card && x.Controller == req.PlayerIndex
                            && !acc.Any(a => a.AttackerId == x.ObjectId));
                        acc.Add(new AttackAssignment(p.ObjectId, s[3].GetInt32()));
                        return acc;
                    });
                    Send(new DeclareAttackersResponse(req.RequestId, req.PlayerIndex, [.. list]));
                    Settle();
                    break;
                }
            case "block":   // ["block", seat, blocker, attacker]
                {
                    var req = Until<DeclareBlockersRequest>(s[1].GetInt32());
                    var b = Perm(s[2].GetString()!, s[1].GetInt32());
                    var a = engine.ViewFor(0).Battlefield.First(x => x.DefinitionId == s[3].GetString() && x.AttackingPlayer != null);
                    Send(new DeclareBlockersResponse(req.RequestId, req.PlayerIndex, [new BlockAssignment(b.ObjectId, a.ObjectId)]));
                    Settle();
                    break;
                }
            case "answer": answers.Enqueue(s[1].Clone()); break;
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
            case DiscardRequest d: Send(new DiscardResponse(id, p, [.. d.HandCardIds.Take(d.CountToDiscard)])); break;
            case TargetSelectionRequest t: Send(new TargetSelectionResponse(id, p, Targets(t.Options))); break;
            case AbilityTargetsRequest t: Send(new AbilityTargetsResponse(id, p, Targets(t.Options))); break;
            case TriggerOrderRequest t: Send(new TriggerOrderResponse(id, p, t.TriggerIds)); break;
            case ReplacementOrderRequest r: Send(new ReplacementOrderResponse(id, p, r.CandidateReplacementIds)); break;
            case OptionalEffectRequest o:
                {
                    asked.Add($"optional seat={p} cost={o.Cost?.Total.ToString() ?? "-"}");
                    Send(new OptionalEffectResponse(id, p, Answer("use")?.GetBoolean() ?? true));
                    break;
                }
            case ManaSourcesRequest m: Send(new ManaSourcesResponse(id, p, m.Suggested)); break;
            case AbilityManaPaymentRequest: Send(new AbilityManaPaymentResponse(id, p, 0)); break;
            case AbilityCostChoiceRequest: Send(new AbilityCostChoiceResponse(id, p, 0)); break;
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
                        asked.Add($"color seat={p} amount={m.Amount}");
                        if (Answer("color") is { } c) pick = m.Options.IndexOf(Enum.Parse<ManaColor>(c.GetString()!));
                    }
                    Send(new ManaChoiceResponse(id, p, pick));
                    break;
                }
            case EntryChoiceRequest e: Send(new EntryChoiceResponse(id, p, Answer("word")?.GetString() ?? e.Options[0])); break;
            case ChooseWordRequest e: Send(new ChooseWordResponse(id, p, Answer("word")?.GetString() ?? e.Options[0])); break;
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
        var chosen = new List<Target>();
        foreach (var t in targets)
        {
            if (t.TryGetProperty("player", out var pl)) { chosen.Add(new Target(TargetType.Player, pl.GetInt32())); continue; }
            var perm = Perm(t.GetProperty("card").GetString()!, t.TryGetProperty("seat", out var s) ? s.GetInt32() : null);
            chosen.Add(new Target(TargetType.Permanent, perm.ObjectId));
        }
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
                    case "keyword": Expect(p.Keywords.Contains(f.Value.GetString()!), $"{card} has no {f.Value}: {string.Join(",", p.Keywords)}"); break;
                    case "noKeyword": Expect(!p.Keywords.Contains(f.Value.GetString()!), $"{card} has {f.Value}"); break;
                }
        }
        foreach (var f in c.EnumerateObject())
            switch (f.Name)
            {
                case "life": Same(me.Life, f.Value, $"seat {seat} life"); break;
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
                case "rolled": Same(Rolls().Count, f.Value, "dice rolled"); break;
                case "asked":   // the questions asked since the last such check, exactly
                    var list = Strings(f.Value);
                    Expect(asked.SequenceEqual(list), $"asked [{string.Join("; ", asked)}], expected [{string.Join("; ", list)}]");
                    asked.Clear();
                    break;
            }
    }
}
