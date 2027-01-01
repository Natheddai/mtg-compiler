// Reference implementation of "is this v0.6 card supported?" as a pure function of the SERIALIZED capabilities manifest.
//
// This file deliberately uses nothing from the engine: no DslVocabulary, no V06Tables, no SubtypeTable, no CardDefinition.
// It only parses the manifest JSON text it is given. If the oracle accepts a card the loader rejects, the manifest
// over-promises; if it rejects a card the loader accepts, the manifest under-reports. Either fails the grid.
//
// INPUT CONTRACT (0.3.3, ruling 9be8fc7 F3): the card is assumed SCHEMA-VALID. Validate it against the JSON schema its file
// stamps first; on schema-invalid input this oracle's verdict is meaningless (it may say supported, e.g. for
// {"kind":"spell"} inside `abilities`, which the schema rejects). The loader never accepts such a card.
// Every comparison is on decoded JSON values, never raw text ("\u0070layer" is "player", F5).
//
// The same source ships in contract/oracle/ManifestOracle.cs.txt as documentation for the compiler to port. Constraints are
// DATA (closed grammar: implies / forbids over {path, op, value}); this file contains no constraint names.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;

namespace MtgEngine.Tests;

public sealed class ManifestOracle
{
    public sealed record Result(bool Supported, string? Cause, IReadOnlyList<string> Causes);

    private readonly JsonElement M;     // whole manifest
    private readonly JsonElement V;     // manifest.v06
    private readonly string[] Ranks;    // cause order, lowest rank wins
    private readonly List<string> bad = new();
    private readonly Dictionary<string, Dictionary<string, string>> wordOf = new();   // position -> canon(selector) -> word

    public ManifestOracle(string manifestJson)
    {
        M = JsonDocument.Parse(manifestJson).RootElement.Clone();
        V = M.GetProperty("v06");
        Ranks = M.GetProperty("rejectionCauses").EnumerateArray().Select(x => x.GetString()!).ToArray();
    }

    private ManifestOracle(ManifestOracle proto) { M = proto.M; V = proto.V; Ranks = proto.Ranks; wordOf = proto.wordOf; }

    private int minor = 6;
    /// <summary>0.3.2: an entry (node or field) carrying "since" exists only in files of that schema version or later.</summary>
    private bool SinceReached(string v) => int.Parse(v.Split('.')[1]) <= minor;
    private bool InVersion(JsonElement spec) => !Prop(spec, "since", out var sv) || int.Parse(sv.GetString()!.Split('.')[1]) <= minor;

    public Result Check(string cardJson, string version = "0.6")
    {
        var o = new ManifestOracle(this) { minor = int.Parse(version.Split('.')[1]) };
        o.BuildWords();
        using var d = JsonDocument.Parse(cardJson);
        if (!o.CastWays(d.RootElement) && !o.Modes(d.RootElement) && !o.Dfc(d.RootElement)) o.Card(d.RootElement);
        o.XAmountsO(d.RootElement); // D96
        if (o.bad.Count == 0) return new Result(true, null, o.bad);
        string top = o.bad.OrderBy(c => Array.IndexOf(Ranks, c)).First();
        return new Result(false, top, o.bad);
    }

    private bool asMode; // this card is one mode of another (manifest v06.modes): its spell is judged as an effect list, of one effect too

    /// <summary>Manifest v06.castWays (D101): a spell with `overload` or `flashback` is judged as the card without it, and an overloaded one once more with "each" for "target".
    /// False: neither, or an older file.</summary>
    private bool CastWays(JsonElement c)
    {
        if (!V.TryGetProperty("castWays", out var w) || !InVersion(w) || c.ValueKind != JsonValueKind.Object || !Prop(c, "spell", out var sp) || sp.ValueKind != JsonValueKind.Object) return false;
        var has = w.GetProperty("fields").EnumerateArray().Select(f => f.GetString()!).Where(f => sp.TryGetProperty(f, out _)).ToList();
        if (has.Count == 0) return false;
        if (has.Count > w.GetProperty("perCard").GetInt32() || w.GetProperty("notBeside").EnumerateArray().Any(f => sp.TryGetProperty(f.GetString()!, out _)) || (Str(c, "manaCost") ?? "").Contains("{X}")) { Bad("Unimplemented"); return true; }
        if (!(Prop(c, "types", out var ty) && ty.ValueKind == JsonValueKind.Array && ty.EnumerateArray().Any(t => t.ValueKind == JsonValueKind.String && Has(w.GetProperty("types"), t.GetString()!)))) { Bad("Structure"); return true; }
        string? Mana(JsonElement v) => v.ValueKind != JsonValueKind.String ? "Structure" : System.Text.RegularExpressions.Regex.IsMatch(v.GetString()!, Str(w, "manaPattern")!) ? null : "Unimplemented";
        System.Text.Json.Nodes.JsonObject Copy() { var o = System.Text.Json.Nodes.JsonNode.Parse(c.GetRawText())!.AsObject(); o["spell"]!.AsObject().Remove(has[0]); return o; }
        var judged = new List<(System.Text.Json.Nodes.JsonObject Card, bool Mode)> { (Copy(), false) };
        var cost = sp.GetProperty(has[0]);
        if (has[0] == "overload")
        {
            if (Mana(cost) is { } why) { Bad(why); return true; }
            var how = w.GetProperty("overloaded"); var o = Copy(); var s = o["spell"]!.AsObject(); int n = 0;
            if (s["effects"] is System.Text.Json.Nodes.JsonArray fx)
                foreach (var t in fx.Select(e => e is System.Text.Json.Nodes.JsonObject eo ? eo["target"] as System.Text.Json.Nodes.JsonObject : null))
                    if (t != null && t[Str(how, "without")!] == null && t["mode"] is System.Text.Json.Nodes.JsonValue m && m.TryGetValue(out string? ms) && ms == Str(how, "was")) { t["mode"] = Str(how, "mode"); n++; }
            if (n == 0) { Bad("Unimplemented"); return true; }
            s["targets"] = Str(how, "targets"); judged.Add((o, true));
        }
        else
        {
            var tapRule = w.GetProperty("tap");
            if (cost.ValueKind != JsonValueKind.Object || cost.EnumerateObject().Count() != 1) { Bad("Structure"); return true; }
            var only = cost.EnumerateObject().First();
            bool Words(JsonElement v, Func<string, bool> ok) => v.ValueKind == JsonValueKind.Array && v.GetArrayLength() > 0 && v.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String && ok(x.GetString()!));
            bool tap = only.Name == "tap" && only.Value.ValueKind == JsonValueKind.Object && Str(only.Value, "of") == Str(tapRule, "of") && Str(only.Value, "controller") == Str(tapRule, "controller")
                && only.Value.EnumerateObject().All(f => Has(tapRule.GetProperty("fields"), f.Name) && (f.Name is "of" or "controller" || Words(f.Value, x => f.Name == "types" ? DslVocabulary.CardTypeNames.Contains(x) : f.Name == "colors" ? x.Length == 1 && "WUBRG".Contains(x) : x.Length > 0)))
                && !(Prop(c, "keywords", out var kw) && kw.ValueKind == JsonValueKind.Array && kw.EnumerateArray().Any(k => k.ValueKind == JsonValueKind.String && Has(tapRule.GetProperty("notKeywords"), k.GetString()!)));
            if (!(only.Name == "mana" && Mana(only.Value) == null) && !tap) { Bad("Unimplemented"); return true; }
        }
        foreach (var (card, mode) in judged)
        {
            var one = new ManifestOracle(this) { minor = minor, asMode = mode };
            one.BuildWords();
            using var cd = JsonDocument.Parse(card.ToJsonString());
            if ((mode || !one.Modes(cd.RootElement)) && !one.Dfc(cd.RootElement)) one.Card(cd.RootElement);
            one.XAmountsO(cd.RootElement);
            bad.AddRange(one.bad);
        }
        return true;
    }

    /// <summary>Manifest v06.modes: a card with `modes` on its spell or one activated ability, or a spell with `gift`, is judged as one ordinary card
    /// for each mode. False: neither, or an older file.</summary>
    private bool Modes(JsonElement c)
    {
        if (!V.TryGetProperty("modes", out var mm) || !InVersion(mm) || c.ValueKind != JsonValueKind.Object) return false;
        bool isSpell = Prop(c, "spell", out var sp) && sp.ValueKind == JsonValueKind.Object, hasGift = isSpell && sp.TryGetProperty("gift", out _);
        var hosts = new List<(string Where, int At, JsonElement Host)>();
        if (isSpell && sp.TryGetProperty("modes", out _)) hosts.Add(("spell", -1, sp));
        if (Prop(c, "abilities", out var abs) && abs.ValueKind == JsonValueKind.Array)
            for (int i = 0; i < abs.GetArrayLength(); i++) if (abs[i].ValueKind == JsonValueKind.Object && abs[i].TryGetProperty("modes", out _)) hosts.Add((Str(abs[i], "kind") ?? "", i, abs[i]));
        bool promised = isSpell && Conditions(sp).Contains(Str(mm, "giftCondition"));
        if (hosts.Count == 0 && !hasGift && !promised) return false;
        if (!hasGift && promised) { Bad("Constraint"); return true; }
        if (hasGift && Str(sp, "gift") is not string g) { Bad("Structure"); return true; } else if (hasGift && !Has(mm.GetProperty("gifts"), Str(sp, "gift")!)) { Bad("Unimplemented"); return true; }
        if (hosts.Count > mm.GetProperty("perCard").GetInt32()) { Bad("Unimplemented"); return true; }
        var cards = new List<System.Text.Json.Nodes.JsonObject>();
        System.Text.Json.Nodes.JsonObject Copy() { var o = System.Text.Json.Nodes.JsonNode.Parse(c.GetRawText())!.AsObject(); if (isSpell) o["spell"]!.AsObject().Remove("gift"); return o; }
        if (hosts.Count == 0) cards.Add(Copy());
        else
        {
            var (kind, at, host) = hosts[0];
            if (!Has(mm.GetProperty("kinds"), kind)) { Bad(kind == "triggered" ? "Unimplemented" : "Structure"); return true; }
            bool Known(JsonElement o, JsonElement fields) // false: judged
            {
                foreach (var f in o.EnumerateObject())
                    if (mm.GetProperty("refused").TryGetProperty(f.Name, out _)) { Bad("Unimplemented"); return false; }
                    else if (!Has(fields, f.Name)) { Bad("Structure"); return false; }
                return true;
            }
            if (kind == "spell" ? host.EnumerateObject().Any(f => !Has(mm.GetProperty("besideSpellModes"), f.Name)) : host.TryGetProperty("effects", out _)) { Bad("Structure"); return true; }
            var ms = host.GetProperty("modes");
            if (ms.ValueKind != JsonValueKind.Object) { Bad("Structure"); return true; }
            if (!Known(ms, mm.GetProperty("fields"))) return true;
            if (!Prop(ms, "list", out var list) || list.ValueKind != JsonValueKind.Array || list.GetArrayLength() < 2) { Bad("Structure"); return true; }
            int N(JsonElement o, string f) => Prop(o, f, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int n) ? n : 0;
            int least = N(ms, "least"), most = N(ms, "most"), count = list.GetArrayLength();
            if (least < 1 || most < least || most > count) { Bad("Parameter"); return true; }
            bool higher = Prop(ms, "mostIf", out var mi);
            if (higher)
            {
                if (mi.ValueKind != JsonValueKind.Object || mi.EnumerateObject().Any(f => f.Name is not ("most" or "if")) || N(mi, "most") <= most || N(mi, "most") > count) { Bad("Parameter"); return true; }
                if (!Prop(mi, "if", out var cond) || cond.ValueKind != JsonValueKind.Object || cond.EnumerateObject().Count() != 1 || Str(cond, "condition") is not string cn || !Has(mm.GetProperty("mostIfConditions"), cn)) { Bad("Unimplemented"); return true; }
            }
            if (kind == "activated" && (least != 1 || most != mm.GetProperty("activatedLeastMost").GetInt32() || higher)) { Bad("Unimplemented"); return true; }
            foreach (var m in list.EnumerateArray())
            {
                if (m.ValueKind != JsonValueKind.Object) { Bad("Structure"); return true; }
                if (!Known(m, mm.GetProperty(kind + "ModeFields"))) return true;
                if (m.TryGetProperty("name", out var nm) && nm.ValueKind != JsonValueKind.String) { Bad("Structure"); return true; }
                var o = Copy(); var h = kind == "spell" ? o["spell"]!.AsObject() : o["abilities"]![at]!.AsObject();
                h.Remove("modes");
                foreach (var f in new[] { "targets", "effects" }) if (m.TryGetProperty(f, out var v)) h[f] = System.Text.Json.Nodes.JsonNode.Parse(v.GetRawText());
                cards.Add(o);
            }
        }
        foreach (var card in cards)
        {
            var one = new ManifestOracle(this) { minor = minor, asMode = true };
            one.BuildWords();
            using var cd = JsonDocument.Parse(card.ToJsonString());
            if (!one.Dfc(cd.RootElement)) one.Card(cd.RootElement);
            one.XAmountsO(cd.RootElement); // D96
            bad.AddRange(one.bad);
        }
        return true;
    }
    private static IEnumerable<string> Conditions(JsonElement v) => v.ValueKind switch
    {
        JsonValueKind.Array => v.EnumerateArray().SelectMany(Conditions),
        JsonValueKind.Object => v.EnumerateObject().SelectMany(p => p.Name == "condition" && p.Value.ValueKind == JsonValueKind.String ? new[] { p.Value.GetString()! } : Conditions(p.Value)),
        _ => Enumerable.Empty<string>(),
    };

    /// <summary>Manifest v06.replacementFields: the fields a replacement ability takes, at each level.</summary>
    private void ReplacementFields(JsonElement a)
    {
        foreach (var level in V.GetProperty("replacementFields").EnumerateObject())
            if ((level.Name == "ability" ? a : Prop(a, level.Name, out var o) ? o : default) is { ValueKind: JsonValueKind.Object } at && at.EnumerateObject().Any(f => !Has(level.Value, f.Name))) Bad("Structure");
    }

    private void BuildWords()
    {
        foreach (var pos in V.GetProperty("selector").GetProperty("shorthands").EnumerateObject())
        {
            var m = new Dictionary<string, string>();
            foreach (var w in pos.Value.EnumerateObject()) { using var d = JsonDocument.Parse(w.Value.GetString()!); m[Canon(d.RootElement)] = w.Name; }
            wordOf[pos.Name] = m;
        }
    }

    private void Bad(string cause) => bad.Add(cause);

    /// <summary>0.3.38 (manifest `v06.selector.chosen`): a `{"chosen": kind}` list entry: Vocabulary before `since`, Structure when it
    /// isn't exactly that, Parameter for a kind the field doesn't hold, Unimplemented outside `positions`.</summary>
    private bool ModeTarget(JsonElement v, JsonElement owner, string kind)
    {
        foreach (var key in new[] { "eachTarget", "randomTarget", "chosenObjects" }) // 0.3.48: chosenObjects (608.2c), its `destinations` too
        {
            if (!V.TryGetProperty(key, out var sp) || !InVersion(sp) || Str(owner, "node") is not string node) continue;
            if (!Prop(sp.GetProperty("nodes"), node, out var kinds) || !Has(kinds, kind)) continue;
            if (Prop(sp, "destinations", out var dests) && !(Str(owner, "destination") is string dst && Has(dests, dst))) continue;
            if (Str(v, "of") == Str(sp, "of") && Str(v, "mode") == Str(sp, "mode") && v.EnumerateObject().All(x => Has(sp.GetProperty("fields"), x.Name))) return true;
        }
        return false;
    }

    /// <summary>0.3.42 (manifest v06.combatTarget, 506.4): of, mode and types as given, fields among `fields`, and exactly one more
    /// field: `state` of `states` values, or `anyOf` of at least two members, each `{state: [one of states]}`.</summary>
    private bool CombatTarget(JsonElement v, JsonElement owner, string kind)
    {
        if (!V.TryGetProperty("combatTarget", out var ct) || !InVersion(ct) || Str(owner, "node") is not string node) return false;
        if (!Prop(ct.GetProperty("nodes"), node, out var kinds) || !Has(kinds, kind)) return false;
        if (Str(v, "of") != Str(ct, "of") || Str(v, "mode") != Str(ct, "mode") || !v.EnumerateObject().All(x => Has(ct.GetProperty("fields"), x.Name))) return false;
        if (!Prop(v, "types", out var ty) || Canon(ty) != Canon(ct.GetProperty("types"))) return false;
        var states = ct.GetProperty("states");
        bool st = Prop(v, "state", out var sv), any = Prop(v, "anyOf", out var av);
        if (st == any) return false;
        if (st) return sv.ValueKind == JsonValueKind.Array && sv.GetArrayLength() > 0 && sv.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String && Has(states, x.GetString()!));
        return av.ValueKind == JsonValueKind.Array && av.GetArrayLength() >= 2 && av.EnumerateArray().All(m => m.ValueKind == JsonValueKind.Object
            && m.EnumerateObject().Count() == 1 && Prop(m, "state", out var ms) && ms.ValueKind == JsonValueKind.Array && ms.GetArrayLength() == 1
            && ms[0].ValueKind == JsonValueKind.String && Has(states, ms[0].GetString()!));
    }

    /// <summary>0.3.42 (manifest v06.attachThenReflexive, §10; 603.12): the whole two-effect shape: attach target permanents (the
    /// attachment selector: of, mode, controller as given, fields among `fields`, a quantity of a listed kind with n absent or at least 1)
    /// to a triggerTarget-shaped `to`, then a reflexive node whose `when` is a listed key with exactly `atLeast`, whose ability is one
    /// damage with the given source and amount and a target with of, mode, fields as given and exactly that quantity.</summary>
    private bool AttachThenReflexive(JsonElement effects, string kind)
    {
        if (!V.TryGetProperty("attachThenReflexive", out var m) || !InVersion(m) || !Has(m.GetProperty("kinds"), kind)) return false;
        if (effects.ValueKind != JsonValueKind.Array || effects.GetArrayLength() != 2) return false;
        static bool Only(JsonElement o, params string[] ks) => o.ValueKind == JsonValueKind.Object && o.EnumerateObject().Count() == ks.Length && ks.All(k => o.TryGetProperty(k, out _));
        static bool StrList(JsonElement o, string k) => !o.TryGetProperty(k, out var a) || (a.ValueKind == JsonValueKind.Array && a.GetArrayLength() > 0 && a.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String));
        var at = effects[0]; var rf = effects[1];
        if (!Only(at, "node", "attachment", "to") || Str(at, "node") != "attach") return false;
        var ms = m.GetProperty("attachment"); var am = at.GetProperty("attachment");
        if (am.ValueKind != JsonValueKind.Object || Str(am, "of") != Str(ms, "of") || Str(am, "mode") != Str(ms, "mode") || Str(am, "controller") != Str(ms, "controller")
            || !am.EnumerateObject().All(x => Has(ms.GetProperty("fields"), x.Name)) || !StrList(am, "subtypes") || !StrList(am, "types")) return false;
        if (!Prop(am, "quantity", out var aq) || aq.ValueKind != JsonValueKind.Object || Str(aq, "kind") is not string aqk || !Has(ms.GetProperty("quantity"), aqk)
            || aq.EnumerateObject().Any(x => x.Name is not ("kind" or "n")) || (Prop(aq, "n", out var an) && (!an.TryGetInt32(out int anv) || anv < 1))) return false;
        if (Str(m, "to") != "triggerTarget" || !TriggerTargetShape(at.GetProperty("to"), V.GetProperty("triggerTarget"))) return false;
        if (!Only(rf, "node", "when", "ability") || Str(rf, "node") != "reflexive") return false;
        var wh = rf.GetProperty("when");
        if (wh.ValueKind != JsonValueKind.Object || wh.EnumerateObject().Count() != 1) return false;
        var wk = wh.EnumerateObject().First();
        if (!Has(m.GetProperty("when"), wk.Name) || !Only(wk.Value, "atLeast") || Canon(wk.Value.GetProperty("atLeast")) != Canon(m.GetProperty("atLeast"))) return false;
        var ab = rf.GetProperty("ability");
        if (!Only(ab, "effects") || ab.GetProperty("effects").ValueKind != JsonValueKind.Array || ab.GetProperty("effects").GetArrayLength() != 1) return false;
        var d = ab.GetProperty("effects")[0]; var ds = m.GetProperty("damage");
        if (!Only(d, "node", "source", "amount", "target") || Str(d, "node") != "damage") return false;
        if (Canon(d.GetProperty("source")) != Canon(ds.GetProperty("source")) || Canon(d.GetProperty("amount")) != Canon(ds.GetProperty("amount"))) return false;
        var t = d.GetProperty("target"); var ts = ds.GetProperty("target");
        return t.ValueKind == JsonValueKind.Object && Str(t, "of") == Str(ts, "of") && Str(t, "mode") == Str(ts, "mode")
               && t.EnumerateObject().All(x => Has(ts.GetProperty("fields"), x.Name)) && StrList(t, "subtypes") && StrList(t, "types")
               && Prop(t, "quantity", out var tq) && Canon(tq) == Canon(ts.GetProperty("quantity"));
    }

    /// <summary>0.3.42 (manifest v06.grantAffected, §8): a grantAbility static's `affected` selector: of, mode and controller as
    /// given, fields among `fields`, every `required` field present (subtypes: a non-empty array of strings).</summary>
    private bool GrantAffected(JsonElement v, JsonElement owner)
    {
        if (!V.TryGetProperty("grantAffected", out var ga) || !InVersion(ga) || Str(owner, "static") is not string st || !Has(ga.GetProperty("nodes"), st)) return false;
        if (Str(v, "of") != Str(ga, "of") || Str(v, "mode") != Str(ga, "mode") || Str(v, "controller") != Str(ga, "controller")) return false;
        if (!v.EnumerateObject().All(x => Has(ga.GetProperty("fields"), x.Name))) return false;
        if (!ga.GetProperty("required").EnumerateArray().All(r => Prop(v, r.GetString()!, out _))) return false;
        return Prop(v, "subtypes", out var su) && su.ValueKind == JsonValueKind.Array && su.GetArrayLength() > 0 && su.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String);
    }

    private bool GraveyardCard(JsonElement v, JsonElement owner)
    {
        if (!V.GetProperty("triggerTarget").TryGetProperty("graveyardCard", out var g) || !InVersion(g) || Str(owner, "node") is not string node) return false;
        if (!Has(g.GetProperty("nodes"), node)) return false;
        foreach (var k in new[] { "of", "mode", "controller", "zone" }) if (Str(v, k) != Str(g, k)) return false;
        return v.EnumerateObject().All(x => Has(g.GetProperty("fields"), x.Name));
    }

    private bool Since(JsonElement v) => int.Parse(v.GetString()!.Split('.')[1]) <= minor;
    /// <summary>Batch 7b (manifest v06.namedCounters): a counter name without a rule of its own; null: not a name at all; false: it has rules.</summary>
    private bool? NamedCounter(string s)
    {
        var nc = V.GetProperty("namedCounters");
        return Has(nc.GetProperty("ruled"), s) ? false : System.Text.RegularExpressions.Regex.IsMatch(s, nc.GetProperty("pattern").GetString()!) ? true : null;
    }

    private void ChosenEntry(JsonElement e, string field, string position, JsonElement sel)
    {
        if (!V.GetProperty("selector").TryGetProperty("chosen", out var ch) || !InVersion(ch)) { Bad("Vocabulary"); return; }
        if (e.EnumerateObject().Count() != 1 || Str(e, "chosen") is not string kind) { Bad("Structure"); return; }
        if (!Prop(ch.GetProperty("fields"), field, out var want) || want.GetString() != kind) { Bad("Parameter"); return; }
        if (Prop(ch, "positionsSince", out var cps) && Prop(cps, position, out var cpv) && Since(cpv) // batch 7b
            && (position != "triggerSource" || Str(sel, "of") == Str(ch, "triggerSourceOf"))) return;
        if (!Has(ch.GetProperty("positions"), position)) Bad("Unimplemented");
    }

    // ---------------------------------------------------------------- small readers
    private static bool Has(JsonElement arr, string s) => arr.ValueKind == JsonValueKind.Array && arr.EnumerateArray().Any(x => x.ValueKind == JsonValueKind.String && x.GetString() == s);
    private static bool Prop(JsonElement o, string n, out JsonElement v) { v = default; return o.ValueKind == JsonValueKind.Object && o.TryGetProperty(n, out v); }
    private static string? Str(JsonElement o, string n) => Prop(o, n, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
    private static bool Flag(JsonElement o, string n) => Prop(o, n, out var v) && v.ValueKind == JsonValueKind.True;
    private JsonElement Subtypes => V.GetProperty("subtypes");
    /// <summary>The manifest's subtype normalization (`v06.subtypeNormalize`, character -> replacement), applied before lookup.</summary>
    private string NormSub(string s)
    {
        if (V.TryGetProperty("subtypeNormalize", out var m)) foreach (var p in m.EnumerateObject()) s = s.Replace(p.Name, p.Value.GetString());
        return s;
    }

    /// <summary>0.3.38 (`v06.dfc`, since 0.27): a dfc card's shape, then each face judged as a card. False: not a dfc card here.</summary>
    private bool Dfc(JsonElement c)
    {
        if (!V.TryGetProperty("dfc", out var spec) || !InVersion(spec) || Str(c, "layout") != Str(spec, "layout")) return false;
        foreach (var p in c.EnumerateObject()) if (!Has(spec.GetProperty("cardFields"), p.Name)) { Bad("Structure"); return true; }
        foreach (var r in spec.GetProperty("required").EnumerateArray()) if (!Prop(c, r.GetString()!, out _)) { Bad("Structure"); return true; }
        if (Str(c, "id") == null || Str(c, "oracleId") == null) { Bad("Structure"); return true; }
        var faces = c.GetProperty("faces");
        if (faces.ValueKind != JsonValueKind.Array || faces.GetArrayLength() != spec.GetProperty("faces").GetInt32()
            || faces.EnumerateArray().Any(f => f.ValueKind != JsonValueKind.Object)) { Bad("Structure"); return true; }
        foreach (var f in faces.EnumerateArray())
            foreach (var k in spec.GetProperty("faceForbidden").EnumerateArray()) if (Prop(f, k.GetString()!, out _)) { Bad("Structure"); return true; }
        if (spec.GetProperty("backManaCost").ValueKind == JsonValueKind.False && Prop(faces[1], "manaCost", out _)) { Bad("Structure"); return true; }
        var front = System.Text.Json.Nodes.JsonNode.Parse(faces[0].GetRawText())!.AsObject();
        var back = System.Text.Json.Nodes.JsonNode.Parse(faces[1].GetRawText())!.AsObject();
        front["id"] = Str(c, "id"); front["oracleId"] = Str(c, "oracleId");
        if (Prop(c, "colorIdentity", out var ci)) front["colorIdentity"] = System.Text.Json.Nodes.JsonNode.Parse(ci.GetRawText());
        string sfx = Str(spec, "backIdSuffix")!;
        back["id"] = Str(c, "id") + sfx; back["oracleId"] = Str(c, "oracleId") + sfx; back["manaCost"] = "";
        if (V.TryGetProperty("enchant", out var ens) && InVersion(ens) && Has(ens.GetProperty("notWithLayouts"), Str(spec, "layout")!)
            && faces.EnumerateArray().Any(f => OwnEnchants(f, Str(ens, "keyword")!).Count > 0)) Bad("Unimplemented"); // D98
        if (V.TryGetProperty("planeswalkers", out var pws) && InVersion(pws) && !pws.GetProperty("dfcFace").GetBoolean()
            && faces.EnumerateArray().Any(f => Strings(f, "types", true)?.Contains(Str(pws, "type")!) == true)) Bad("Unimplemented"); // D107
        if (V.TryGetProperty("sagas", out var sgs) && InVersion(sgs) && !sgs.GetProperty("dfcFace").GetBoolean()
            && faces.EnumerateArray().Any(f => Strings(f, "subtypes", true)?.Any(s => NormSub(s) == Str(sgs, "subtype")) == true
                || Prop(f, "abilities", out var fa) && fa.ValueKind == JsonValueKind.Array && fa.EnumerateArray().Any(a => Str(a, "kind") == Str(sgs, "kind")))) Bad("Unimplemented"); // D118
        foreach (var face in new[] { front, back }) { using var fd = JsonDocument.Parse(face.ToJsonString()); Card(fd.RootElement.Clone()); }
        return true;
    }

    /// <summary>D107 (manifest planeswalkers): the type and its number go together; a loyalty cost is the one cost of an activated ability such a card has itself, without the fields named.</summary>
    private static bool PlaneswalkerOk(JsonElement c, JsonElement pw, List<string>? types)
    {
        string field = Str(pw, "field")!, cost = Str(pw, "cost")!;
        bool one = types != null && types.Contains(Str(pw, "type")!), has = Prop(c, field, out var n);
        if (one != has || has && !(n.ValueKind == JsonValueKind.Number && n.TryGetInt32(out int v) && v >= pw.GetProperty("loyaltyMin").GetInt32())) return false;
        bool Costs(JsonElement a) => a.ValueKind == JsonValueKind.Object && Prop(a, "costs", out var cs) && cs.ValueKind == JsonValueKind.Array && cs.EnumerateArray().Any(k => k.ValueKind == JsonValueKind.Object && Str(k, "cost") == cost);
        if (!Prop(c, "abilities", out var abs) || abs.ValueKind != JsonValueKind.Array) return true;
        return abs.EnumerateArray().Where(a => a.ValueKind == JsonValueKind.Object).All(a => !(Prop(a, "ability", out var g) && Costs(g))
            && (!Costs(a) || one && Str(a, "kind") == "activated" && a.GetProperty("costs").GetArrayLength() == 1 && !pw.GetProperty("costNotWith").EnumerateArray().Any(f => Prop(a, f.GetString()!, out _))));
    }

    // ---------------------------------------------------------------- card
    /// <summary>Manifest v06.classLevels (D109): a Class (or a card with a level bar) is judged as the card that has the abilities of every level, each bar replaced by `judgedAs` with its cost,
    /// and without the Class subtype. True: refused here.</summary>
    private bool ClassCard(ref JsonElement c)
    {
        if (!V.TryGetProperty("classLevels", out var m) || !InVersion(m) || c.ValueKind != JsonValueKind.Object) return false;
        bool Bar(JsonElement a) => Str(a, "kind") == Str(m, "kind");
        bool IsClass(JsonElement s) => s.ValueKind == JsonValueKind.String && NormSub(s.GetString()!) == Str(m, "subtype");
        bool cls = Prop(c, "subtypes", out var st) && st.ValueKind == JsonValueKind.Array && st.EnumerateArray().Any(IsClass);
        var abs = Prop(c, "abilities", out var ab) && ab.ValueKind == JsonValueKind.Array ? ab.EnumerateArray().ToList() : new List<JsonElement>();
        if (!cls && !abs.Any(Bar)) return false;
        bool No(string cause) { Bad(cause); return true; }
        if (!cls) return No("Constraint");
        if (!abs.Any(Bar)) return No("Unimplemented");
        var flat = new System.Text.Json.Nodes.JsonArray(); int next = m.GetProperty("firstLevel").GetInt32(); bool under = false;
        System.Text.Json.Nodes.JsonNode? N(JsonElement e) => System.Text.Json.Nodes.JsonNode.Parse(e.GetRawText());
        foreach (var a in abs)
        {
            if (!Bar(a)) { if (under) return No("Structure"); flat.Add(N(a)); continue; }
            under = true;
            if (a.EnumerateObject().Any(f => !Has(m.GetProperty("fields"), f.Name))) return No("Structure");
            if (!(Prop(a, "level", out var lv) && lv.ValueKind == JsonValueKind.Number && lv.TryGetInt32(out int n) && n == next++)) return No("Parameter");
            if (Str(a, "cost") is not string cost || !Prop(a, "abilities", out var list) || list.ValueKind != JsonValueKind.Array || list.GetArrayLength() == 0) return No("Structure");
            var bar = N(m.GetProperty("judgedAs"))!; foreach (var co in bar["costs"]!.AsArray()) if ((string?)co!["amount"] == "$cost") co["amount"] = cost;
            flat.Add(bar);
            foreach (var u in list.EnumerateArray())
            {
                if (Str(u, "kind") is not string uk || !Has(m.GetProperty("kinds"), uk) || m.GetProperty("notUnder").EnumerateArray().Any(f => Prop(u, f.GetString()!, out _))
                    || uk == "static" && Str(u, "duration") != Str(m, "staticDuration")) return No("Unimplemented");
                flat.Add(N(u));
            }
        }
        var o = N(c)!.AsObject(); o["abilities"] = flat;
        o["subtypes"] = new System.Text.Json.Nodes.JsonArray(st.EnumerateArray().Where(s => !IsClass(s)).Select(N).ToArray());
        using var d = JsonDocument.Parse(o.ToJsonString()); c = d.RootElement.Clone();
        return false;
    }

    /// <summary>Manifest v06.sagas (D118): a Saga is judged as the card in which each chapter is `judgedAs` with its effects, and without the Saga subtype. True: refused here.</summary>
    private bool SagaCard(ref JsonElement c)
    {
        if (!V.TryGetProperty("sagas", out var m) || !InVersion(m) || c.ValueKind != JsonValueKind.Object) return false;
        bool Chapter(JsonElement a) => Str(a, "kind") == Str(m, "kind");
        bool IsSaga(JsonElement s) => s.ValueKind == JsonValueKind.String && NormSub(s.GetString()!) == Str(m, "subtype");
        bool saga = Prop(c, "subtypes", out var st) && st.ValueKind == JsonValueKind.Array && st.EnumerateArray().Any(IsSaga);
        var abs = Prop(c, "abilities", out var ab) && ab.ValueKind == JsonValueKind.Array ? ab.EnumerateArray().ToList() : new List<JsonElement>();
        if (!saga && !abs.Any(Chapter)) return false;
        bool No(string cause) { Bad(cause); return true; }
        if (!saga) return No("Constraint");
        if (!abs.Any(Chapter)) return No("Unimplemented");
        var flat = new System.Text.Json.Nodes.JsonArray(); int next = m.GetProperty("firstChapter").GetInt32();
        System.Text.Json.Nodes.JsonNode? N(JsonElement e) => System.Text.Json.Nodes.JsonNode.Parse(e.GetRawText());
        foreach (var a in abs)
        {
            if (!Chapter(a)) { flat.Add(N(a)); continue; }
            if (a.EnumerateObject().Any(f => !Has(m.GetProperty("fields"), f.Name))) return No("Structure");
            if (!Prop(a, Str(m, "numbers")!, out var ns) || ns.ValueKind != JsonValueKind.Array || ns.GetArrayLength() == 0) return No("Structure");
            if (!Prop(a, "effects", out var ef) || ef.ValueKind != JsonValueKind.Array) return No("Structure");
            foreach (var v in ns.EnumerateArray()) if (v.ValueKind != JsonValueKind.Number || !v.TryGetInt32(out int n) || n != next++) return No("Parameter");
            var one = N(m.GetProperty("judgedAs"))!; one["effects"] = N(ef); flat.Add(one);
        }
        var o = N(c)!.AsObject(); o["abilities"] = flat;
        o["subtypes"] = new System.Text.Json.Nodes.JsonArray(st.EnumerateArray().Where(s => !IsSaga(s)).Select(N).ToArray());
        using var d = JsonDocument.Parse(o.ToJsonString()); c = d.RootElement.Clone();
        return false;
    }

    private void Card(JsonElement c)
    {
        if (ClassCard(ref c)) return; // D109
        if (SagaCard(ref c)) return; // D118
        if (V.TryGetProperty("cardNeeds", out var cn) && InVersion(cn) && c.ValueKind == JsonValueKind.Object && Prop(c, "abilities", out var cab) && cab.ValueKind == JsonValueKind.Array) // D110: this ability only on a card with that one
        {
            bool Has1(string kind, string name) => cab.EnumerateArray().Any(a => a.ValueKind == JsonValueKind.Object && (kind == "static" ? Str(a, "static") == name
                : Prop(a, "effects", out var ef) && V.GetProperty("abilityShapes").GetProperty("shapes").EnumerateArray().Single(x => Str(x, "name") == name) is var sh && Str(a, "kind") == Str(sh, "kind") && Fits(sh.GetProperty("effects"), ef, ef)));
            foreach (var n in cn.GetProperty("needs").EnumerateArray())
            {
                string what = Str(n, "static") != null ? "static" : "shape"; if (Has1(what, Str(n, what)!) && !Has1(what, Str(n, what == "static" ? "withStatic" : "withShape")!)) Bad("Unimplemented");
            }
        }
        if (c.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
        var cardTypes = M.GetProperty("cardTypes");
        var types = Strings(c, "types", true);
        if (types != null)
        {
            if (types.Count == 0) Bad("Structure");
            // D107 (manifest planeswalkers): one more card type from its version on
            bool Known(string t) => Has(cardTypes, t) || V.TryGetProperty("planeswalkers", out var pws) && InVersion(pws) && Str(pws, "type") == t;
            foreach (var t in types) if (!Known(t)) Bad("Vocabulary");
            if (types.Count > 0 && types.All(Known))
            {
                // 0.3.33 (ruling 5d9d7e3): `v06.cardTypeSets` says which sets load. The list is a set (a type written twice counts
                // once); an `alone` type only by itself (Unimplemented). A manifest without the key (before 0.3.33): single types only.
                if (V.TryGetProperty("cardTypeSets", out var sets))
                {
                    if (types.Distinct().Count() > 1 && types.Any(t => Has(sets.GetProperty("alone"), t))) Bad("Unimplemented");
                }
                else if (types.Distinct().Count() != 1) Bad("Unimplemented");
            }
        }
        if (types != null && types.Contains("Enchantment"))
            foreach (var s in Strings(c, "subtypes", false) ?? new()) if (Has(V.GetProperty("unimplementedSubtypes"), NormSub(s))
                && !(V.TryGetProperty("subtypesImplementedSince", out var sis) && Prop(sis, NormSub(s), out var sisv) && Since(sisv))) Bad("Unimplemented"); // 0.3.6 fix (ruling 4ff86d6): the key is under v06
        foreach (var s in Strings(c, "supertypes", false) ?? new()) if (!Has(M.GetProperty("supertypes"), s) && !(V.TryGetProperty("cardSupertypesSince", out var css) && Prop(css, s, out var csv) && int.Parse(csv.GetString()!.Split('.')[1]) <= minor)) Bad("Vocabulary");
        foreach (var s in Strings(c, "subtypes", false) ?? new()) if (!Has(Subtypes, NormSub(s))) Bad("Vocabulary");
        foreach (var k in Strings(c, "keywords", false) ?? new())
            if (!Has(M.GetProperty("keywords"), k.ToLowerInvariant().Replace("-", "_"))
                || (minor >= 6 && M.TryGetProperty("keywordsSince", out var kss) && Prop(kss, k.ToLowerInvariant().Replace("-", "_"), out var ksv) && int.Parse(ksv.GetString()!.Split('.')[1]) > minor)) Bad("Vocabulary"); // 0.3.37 (H3)
        if (Prop(c, "layout", out var lay))
        {
            // exact match (the schema enum is case-sensitive)
            if (lay.ValueKind != JsonValueKind.String) Bad("Structure");
            else if (!Has(M.GetProperty("layouts"), lay.GetString()!))
                Bad(Has(M.GetProperty("layoutsDefinedNotImplemented"), lay.GetString()!) ? "Unimplemented" : "Vocabulary");
            else if (V.TryGetProperty("adventure", out var advSpec0) && Str(advSpec0, "layout") == lay.GetString() && !InVersion(advSpec0))
                Bad("Unimplemented"); // 0.3.13: the adventure layout is implemented from the adventure spec's `since`
            else if (V.TryGetProperty("prepare", out var preSpec0) && Str(preSpec0, "layout") == lay.GetString() && !InVersion(preSpec0))
                Bad("Vocabulary"); // D119: unknown to the older schemas
            else if (V.TryGetProperty("dfc", out var dfcSpec0) && Str(dfcSpec0, "layout") == lay.GetString() && !InVersion(dfcSpec0))
                Bad("Unimplemented"); // 0.3.38: the dfc layout from the dfc spec's `since`
        }
        foreach (var p in c.EnumerateObject())
            if (!Has(V.GetProperty("cardFields"), p.Name)
                || (V.TryGetProperty("cardFieldsSince", out var cfs) && cfs.TryGetProperty(p.Name, out var fsince) && int.Parse(fsince.GetString()!.Split('.')[1]) > minor))
                Bad("Structure"); // unknown card key (0.3.13: or one from a later schema MINOR)
        foreach (var k in M.GetProperty("unsupportedCardKeys").EnumerateArray()) if (Prop(c, k.GetString()!, out _)) Bad("Unimplemented");
        ManaCostSymbols(c);
        if (V.TryGetProperty("planeswalkers", out var pw) && InVersion(pw) && !PlaneswalkerOk(c, pw, types)) Bad("Unimplemented"); // D107
        // D103 (manifest attachOnlyTo): a selector of these word lists, on a card with the subtype
        if (V.TryGetProperty("attachOnlyTo", out var aos) && InVersion(aos) && Prop(c, Str(aos, "field")!, out var ao))
        {
            if (ao.ValueKind != JsonValueKind.Object) Bad("Structure");
            else if (!(Prop(c, "subtypes", out var csub) && Strings(csub) is { } cs && cs.Contains(Str(aos, "cardSubtype")!))) Bad("Constraint");
            else if (Str(ao, "of") != Str(aos, "of") || ao.EnumerateObject().Count() < 2 || !ao.EnumerateObject().All(p => p.Name == "of" || Has(aos.GetProperty("lists"), p.Name) && Strings(p.Value) is { } l
                && l.All(t => p.Name == "types" ? Has(M.GetProperty("cardTypes"), t) : p.Name == "supertypes" ? DslVocabulary.Supertypes.Contains(t) : Subtypes.EnumerateArray().Any(x => x.GetString() == t)))) Bad("Unimplemented");
        }
        // 0.3.21: the card's self cost modifier (manifest `v06.selfCostModifier`), from its `since`.
        if (V.TryGetProperty("alternativeCost", out var alts) && InVersion(alts) && Prop(c, "alternativeCost", out var alt))
        { // E9a (manifest alternativeCost)
            if (alt.ValueKind != JsonValueKind.Object) Bad("Structure");
            else if (alt.EnumerateObject().Count() != 2 || Str(alt, "mana") != Str(alts, "mana") || !Prop(alt, "if", out var aif) || E9aO(aif) != E9aO(alts.GetProperty("if"))) Bad("Unimplemented");
        }
        if (V.TryGetProperty("sneak", out var snk) && InVersion(snk) && Prop(c, "sneak", out var sneak)) // D114 (manifest v06.sneak)
        {
            if (sneak.ValueKind != JsonValueKind.String) Bad("Structure");
            else if (!System.Text.RegularExpressions.Regex.IsMatch(sneak.GetString()!, Str(snk, "manaPattern")!) || snk.GetProperty("notBeside").EnumerateArray().Any(f => Prop(c, f.GetString()!, out _))
                || !(Prop(c, "types", out var sty) && sty.ValueKind == JsonValueKind.Array && Has(sty, Str(snk, "type")!))) Bad("Unimplemented");
        }
        if (V.TryGetProperty("selfCostModifier", out var scs) && InVersion(scs) && Prop(c, "costModifier", out var scm))
        {
            if (scm.ValueKind != JsonValueKind.Object) Bad("Structure");
            else { Fields(scm, scs.GetProperty("fields"), "costModifier", null, scm, null); CostModifierRules(scm, true); }
        }
        // 0.3.22 (manifest `v06.printedColors.colorsSince`): the colour indicator `colors`: an array of strings (Structure), non-empty
        // and no colour twice (Parameter), each a colour (Vocabulary).
        if (V.TryGetProperty("printedColors", out var pcs) && Prop(pcs, "colorsSince", out var pcv) && int.Parse(pcv.GetString()!.Split('.')[1]) <= minor && Prop(c, "colors", out var ci))
        {
            if (ci.ValueKind != JsonValueKind.Array || ci.EnumerateArray().Any(x => x.ValueKind != JsonValueKind.String)) Bad("Structure");
            else
            {
                if (ci.GetArrayLength() == 0) Bad("Parameter");
                foreach (var x in ci.EnumerateArray()) if (!new[] { "B", "G", "R", "U", "W" }.Contains(x.GetString()!)) Bad("Vocabulary");
                if (ci.EnumerateArray().Select(x => x.ToString()).Distinct().Count() != ci.GetArrayLength()) Bad("Parameter");
            }
        }
        Constraints("card", c);
        int wards = 0;
        if (Prop(c, "abilities", out var abs))
        {
            if (abs.ValueKind != JsonValueKind.Array) Bad("Structure");
            else foreach (var a in abs.EnumerateArray())
            {
                if (Str(a, "kind") == "ward") wards++;
                Ability(a, 0);
            }
        }
        if (wards > M.GetProperty("ward").GetProperty("maxPerCard").GetInt32()) Bad("Unimplemented");
        if (M.GetProperty("entryReplacements").GetProperty("chooseWord") is var cwm && Since(cwm.GetProperty("since")) && !ChosenWordsO(c, cwm)) Bad("Unimplemented"); // D99
        if (InVersionMinor("resolutionChoice") && Flag(V.GetProperty("resolutionChoice"), "notAlsoOnEntry") && abs.ValueKind == JsonValueKind.Array)
        { // E8b (607.2d): the kind chosen as the card enters is not chosen again in an effect list
            var rc = V.GetProperty("resolutionChoice");
            var onEntry = abs.EnumerateArray().Where(a => a.ValueKind == JsonValueKind.Object && Str(a, "kind") == "replacement" && Prop(a, "instead", out var i) && i.ValueKind == JsonValueKind.Object && Str(i, "node") == "choose")
                .Select(a => Str(a.GetProperty("instead"), "choose")).ToHashSet();
            bool Again(JsonElement x) => x.ValueKind == JsonValueKind.Array ? x.EnumerateArray().Any(Again) : x.ValueKind == JsonValueKind.Object
                && (Str(x, "node") == Str(rc, "node") && Str(x, Str(rc, "field")!) is string k && onEntry.Contains(k) || x.EnumerateObject().Any(p => p.Name is not ("ability" or "abilities") && Again(p.Value)));
            if (Again(abs) || Again(c)) Bad("Unimplemented");
        }
        if (Prop(c, "spell", out var sp)) { if (sp.ValueKind != JsonValueKind.Object) Bad("Structure"); else Body(sp, "spell"); }
        Adventure(c, types ?? new());
        Prepare(c, types ?? new());
        Enchant(c);
        if (bad.Count == 0 && Flag(V.GetProperty("selector").GetProperty("chosen"), "needsChoice") && Unchosen(c)) Bad("Constraint"); // E9a (607.2d)
    }

    /// <summary>D98 (manifest `v06.enchant`): an Aura and its one enchant ability.</summary>
    private void Enchant(JsonElement c)
    {
        if (!V.TryGetProperty("enchant", out var spec) || !InVersion(spec)) return;
        string word = Str(spec, "keyword")!, field = Str(spec, "field")!, sub = Str(spec, "subtype")!;
        static bool In(JsonElement o, string list, string x) => Prop(o, list, out var l) && l.ValueKind == JsonValueKind.Array && l.EnumerateArray().Any(e => e.ValueKind == JsonValueKind.String && e.GetString() == x);
        int everywhere = 0;
        void Walk(JsonElement x)
        {
            if (x.ValueKind == JsonValueKind.Array) foreach (var e in x.EnumerateArray()) Walk(e);
            if (x.ValueKind != JsonValueKind.Object) return;
            if (Str(x, "kind") == "keyword")
            {
                bool it = Str(x, "keyword") == word;
                if (it) everywhere++;
                if (Prop(x, field, out _) != it) Bad("Slot");
                if (it && spec.GetProperty("withoutFields").EnumerateArray().Any(f => Prop(x, f.GetString()!, out _))) Bad("Slot");
            }
            foreach (var made in spec.GetProperty("notMadeBy").EnumerateObject())
                if ((Str(x, "node") == made.Name || Str(x, "static") == made.Name) && In(x, made.Value.GetString()!, sub)) Bad("Unimplemented");
            foreach (var p in x.EnumerateObject()) Walk(p.Value);
        }
        Walk(c);
        var own = OwnEnchants(c, word);
        if (Flag(spec, "ownAbilitiesOnly") && everywhere != own.Count) Bad("Unimplemented");
        bool aura = In(c, "types", Str(spec, "type")!) && In(c, "subtypes", sub);
        if (aura != own.Count > 0) Bad("Constraint");
        if (own.Count > spec.GetProperty("maxPerCard").GetInt32()) Bad("Unimplemented");
        if (!aura) return;
        if (spec.GetProperty("notWithTypes").EnumerateArray().Any(t => In(c, "types", t.GetString()!))) Bad("Unimplemented");
        if (Str(c, "layout") is string lay && Has(spec.GetProperty("notWithLayouts"), lay)) Bad("Unimplemented");
        var htc = spec.GetProperty("hostTypesChange");
        foreach (var e in own)
            if (Prop(e, field, out var sel) && sel.ValueKind == JsonValueKind.Object)
            {
                if (Str(sel, "of") != Str(spec, "of")) Bad("Unimplemented");
                if (!In(sel, "types", Str(htc, "needsType")!) && c.GetProperty("abilities").EnumerateArray().Any(a => Str(a, "static") == Str(htc, "static") && Prop(a, "affected", out var af) && Str(af, "relation") == "host")) Bad("Unimplemented");
            }
    }
    private static List<JsonElement> OwnEnchants(JsonElement c, string word) => Prop(c, "abilities", out var abs) && abs.ValueKind == JsonValueKind.Array
        ? abs.EnumerateArray().Where(a => Str(a, "kind") == "keyword" && Str(a, "keyword") == word).ToList() : new();

    /// <summary>D119 (CR 723): `v06.prepare`: the card field and the layout go together; the card has one of `cardTypes` and none of `notCardTypes`; the object has only `fields`, all of `required`,
    /// types one of `types`, no `notCostSymbol` in its cost, and a spell.</summary>
    private void Prepare(JsonElement c, List<string> types)
    {
        if (!V.TryGetProperty("prepare", out var spec) || !InVersion(spec)) return;
        bool layout = Str(c, "layout") == Str(spec, "layout");
        if (!Prop(c, "prepare", out var a)) { if (layout) Bad("Structure"); return; }
        if (!layout) Bad("Structure");
        if (!types.Any(t => Has(spec.GetProperty("cardTypes"), t)) || types.Any(t => Has(spec.GetProperty("notCardTypes"), t))) Bad("Unimplemented");
        if (a.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
        ManaCostSymbols(a);
        foreach (var p in a.EnumerateObject()) if (!Has(spec.GetProperty("fields"), p.Name)) Bad("Structure");
        foreach (var r in spec.GetProperty("required").EnumerateArray()) if (!Prop(a, r.GetString()!, out _)) Bad("Structure");
        foreach (var f in new[] { "name", "manaCost", "text" }) if (Prop(a, f, out var v) && v.ValueKind != JsonValueKind.String) Bad("Structure");
        if (Str(a, "manaCost") is string cost && cost.Contains(Str(spec, "notCostSymbol")!, StringComparison.Ordinal)) Bad("Unimplemented");
        if (Prop(a, "types", out _)) { var at = Strings(a, "types", true); if (at != null && !(at.Count == 1 && Has(spec.GetProperty("types"), at[0]))) Bad("Structure"); }
        if (Prop(a, "spell", out var sp)) { if (sp.ValueKind != JsonValueKind.Object) Bad("Structure"); else Body(sp, "spell"); }
    }

    /// <summary>D119: `v06.conditionShapes`: the listed members exactly and at most one of `oneOf` (different card types), or an `of` that is refused.</summary>
    private bool ConditionShape(string cn, JsonElement v)
    {
        if (!V.TryGetProperty("conditionShapes", out var all) || !all.TryGetProperty(cn, out var spec) || !Prop(v, "selector", out var sel) || sel.ValueKind != JsonValueKind.Object) return true;
        if (Prop(spec, "notOf", out var not)) return Str(sel, "of") is not string of || !Has(not, of);
        var fixedPart = spec.GetProperty("selector"); var oneOf = spec.GetProperty("oneOf");
        return fixedPart.EnumerateObject().All(p => Str(sel, p.Name) == p.Value.GetString()) && sel.EnumerateObject().All(p => fixedPart.TryGetProperty(p.Name, out _) || Has(oneOf, p.Name))
            && sel.EnumerateObject().Count(p => Has(oneOf, p.Name)) <= 1 && sel.EnumerateObject().Where(p => Has(oneOf, p.Name)).All(p => Strings(p.Value) is { Count: > 0 } l && l.Distinct().Count() == l.Count && l.All(t => Has(M.GetProperty("cardTypes"), t)));
    }

    /// <summary>0.3.13 (CR 716): `v06.adventure`: the card field and the layout go together; the card is a nonland permanent
    /// card; the object has only `fields`, all of `required`, types one of `types`, subtypes exactly `subtypes`, and a spell.</summary>
    private void Adventure(JsonElement c, List<string> types)
    {
        if (!V.TryGetProperty("adventure", out var spec) || !InVersion(spec)) return;
        bool layoutAdv = Str(c, "layout") == Str(spec, "layout");
        if (!Prop(c, "adventure", out var a)) { if (layoutAdv) Bad("Structure"); return; }
        if (!layoutAdv) Bad("Structure");
        if (types.Any(t => Has(spec.GetProperty("types"), t))) Bad("Structure");
        else if (types.Contains("Land")) Bad("Unimplemented");
        if (a.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
        ManaCostSymbols(a);
        foreach (var p in a.EnumerateObject()) if (!Has(spec.GetProperty("fields"), p.Name)) Bad("Structure");
        foreach (var r in spec.GetProperty("required").EnumerateArray()) if (!Prop(a, r.GetString()!, out _)) Bad("Structure");
        foreach (var f in new[] { "name", "manaCost", "text" }) if (Prop(a, f, out var v) && v.ValueKind != JsonValueKind.String) Bad("Structure");
        if (Prop(a, "types", out _)) { var at = Strings(a, "types", true); if (at != null && !(at.Count == 1 && Has(spec.GetProperty("types"), at[0]))) Bad("Structure"); }
        if (Prop(a, "subtypes", out var stv))
        {
            var want = spec.GetProperty("subtypes").EnumerateArray().Select(x => x.GetString()).ToList();
            var ast = Strings(a, "subtypes", true);
            if (ast != null && !ast.SequenceEqual(want)) Bad("Structure");
        }
        if (Prop(a, "spell", out var sp)) { if (sp.ValueKind != JsonValueKind.Object) Bad("Structure"); else Body(sp, "spell"); }
    }

    private List<string>? Strings(JsonElement o, string n, bool required)
    {
        if (!Prop(o, n, out var a)) { if (required) Bad("Structure"); return required ? null : new(); }
        if (a.ValueKind != JsonValueKind.Array) { Bad("Structure"); return null; }
        var l = new List<string>();
        foreach (var e in a.EnumerateArray()) { if (e.ValueKind != JsonValueKind.String) Bad("Structure"); else l.Add(e.GetString()!); }
        return l;
    }

    // ---------------------------------------------------------------- abilities
    private void Ability(JsonElement a, int depth)
    {
        if (a.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
        var kind = Str(a, "kind");
        if (kind == null) { Bad("Structure"); return; }
        if (!V.GetProperty("abilityKinds").TryGetProperty(kind, out var spec) || !InVersion(spec)) { Bad("Vocabulary"); return; } // 0.3.21: a kind's `since`
        if (!Flag(spec, "supported")) { Bad("Unimplemented"); return; }
        if (Flag(spec, "passthrough")) { ReplacementFields(a); Prevention(a); EntryRules(a); return; }
        Body(a, kind);
        if (depth == 0 && WrittenOutEquip(a)) Bad("Unimplemented"); // E9a (depth 1: the keyword's own expansion)
        if (kind == "activated") ZrActivated(a); // 0.3.49 (manifest v06.zoneReturns)
        if (kind == "triggered") Delayed(a);
        if (kind == "triggered" && Prop(a, "limit", out _) && InVersionMinor("triggerLimit") && V.GetProperty("triggerLimit") is var tl
            && (depth > 0 && !Flag(tl, "granted") || !Prop(a, "trigger", out var tlt) || Str(tlt, "on") != Str(tl, "event") || Prop(tlt, "orOn", out _)
                || !Prop(tlt, "source", out var tls) || Str(tls, "of") != Str(tl, "sourceOf"))
            && !(depth == 0 && tl.GetProperty("also") is var tla && InVersion(tla) && Prop(a, "trigger", out var tat) && Str(tat, "on") == Str(tla, "event") && !Prop(tat, "orOn", out _)
                && Prop(tat, "source", out var tas) && Str(tas, "of") == Str(tla, "sourceOf"))) Bad("Unimplemented"); // E9a (603.2d); D105: `also`
        if (kind == "keyword") ProtectionFrom(a);
        if (kind == "keyword" && depth == 0) Expand(a);
    }

    /// <summary>Review f4da175 F2: a protection keyword (its own or granted by a static) names `from`, with exactly one of colors/quality.</summary>
    private void ProtectionFrom(JsonElement a)
    {
        if (Str(a, "keyword") != "protection") return;
        if (!Prop(a, "from", out var from)) Bad("Slot");
        else if (from.ValueKind == JsonValueKind.Object && Prop(from, "colors", out _) == Prop(from, "quality", out _)) Bad("Parameter");
    }

    /// <summary>0.3.31 (manifest `prevention`): a replacement body is the loader's own shape and passes through, except what the
    /// manifest states: the amount word "all" and the `turn` gate exist from `since`, and the gate only on `turnGateEvents`.</summary>
    private void Prevention(JsonElement a)
    {
        if (!Prop(M, "prevention", out var pv)) return;
        int since = int.Parse(pv.GetProperty("since").GetString()!.Split('.')[1]);
        bool turn = Prop(a, "while", out var w) && Str(w, "condition") == "turn";
        bool all = Prop(a, "instead", out var ins) && Prop(ins, "amount", out var am) && am.ValueKind == JsonValueKind.String && Has(pv.GetProperty("amountWords"), am.GetString()!);
        if ((turn || all) && minor < since) { Bad("Unimplemented"); return; }
        if (turn && !(Prop(a, "replaces", out var r) && Str(r, "event") is string ev && Has(pv.GetProperty("turnGateEvents"), ev))) Bad("Unimplemented");
    }

    /// <summary>0.3.38 (manifest `entryReplacements`): an entersBattlefield replacement before `since` is Unimplemented, and so is
    /// each batch 3 part before its own MINOR (nodesSince, scopesSince, unlessConditionsSince, optionalCost.since); the other scope
    /// takes `otherScopeNodes` only, and optionalCost takes its `kinds` (a `defined` kind is Unimplemented, any other Vocabulary).</summary>
    private void EntryRules(JsonElement a)
    {
        if (!Prop(M, "entryReplacements", out var er) || !Prop(a, "replaces", out var r) || Str(r, "event") != Str(er, "event")) return;
        bool In(JsonElement spec, string key) => !Prop(spec, key, out var sv) || int.Parse(sv.GetString()!.Split('.')[1]) <= minor;
        if (!In(er, "since")) { Bad("Unimplemented"); return; }
        string scope = Str(r, "scope") ?? "self", node = Prop(a, "instead", out var ins) ? Str(ins, "node") ?? "" : "";
        if (!Has(er.GetProperty("scopes"), scope)) Bad("Vocabulary");
        else if (Prop(er, "scopesSince", out var ss) && !In(ss, scope)) Bad("Unimplemented");
        if (!Has(er.GetProperty("nodes"), node)) Bad("Vocabulary");
        else if (Prop(er, "nodesSince", out var ns) && !In(ns, node)) Bad("Unimplemented");
        // D103 (counted): a named counter kind and a counted amount, from their MINOR; before it, and in any other form, Unimplemented
        if (Prop(er, "counted", out var ct) && node == Str(ct, "node") && Prop(a, "instead", out var ie))
        {
            if (Str(ie, "kind") is string ck && !Has(er.GetProperty("counterKinds"), ck) && !(InVersion(ct) && Flag(ct, "namedCounters") && NamedCounter(ck) == true)) Bad("Unimplemented");
            if (Prop(ie, "amount", out var am) && am.ValueKind == JsonValueKind.Object && !(InVersion(ct) && Str(am, "kind") == Str(ct, "amountKind") && am.EnumerateObject().Count() == 2 && Prop(am, "of", out var aof) && OwnPermanents(aof))) Bad("Unimplemented");
        }
        if (scope == "other" && Prop(er, "otherScopeNodes", out var osn) && !Has(osn, node)) Bad("Unimplemented");
        if (scope != "other" && Prop(er, "otherScopeOnlyNodes", out var oso) && Has(oso, node)) Bad("Unimplemented"); // D106
        if (Prop(a, "unless", out var u) && Str(u, "condition") is string uc && Prop(er, "unlessConditionsSince", out var ucs) && !In(ucs, uc)) Bad("Unimplemented");
        if (Prop(a, "optionalCost", out var oc) && Prop(er, "optionalCost", out var ocs))
        {
            if (!In(ocs, "since")) Bad("Unimplemented");
            else if (Str(oc, "kind") is not string k || !Has(ocs.GetProperty("kinds"), k)) Bad(Str(oc, "kind") is string dk && Has(ocs.GetProperty("defined"), dk) ? "Unimplemented" : "Vocabulary");
            else if (!Has(ocs.GetProperty("nodes"), node)) Bad("Unimplemented");
        }
    }

    /// <summary>0.3.31 (manifest `delayedTriggers`): a delayed trigger cannot carry these effects or flags yet (Unimplemented).</summary>
    private void Delayed(JsonElement a)
    {
        if (!Prop(a, "delayUntil", out _) || !Prop(M, "delayedTriggers", out var dt) || !Prop(a, "effects", out var effs) || effs.ValueKind != JsonValueKind.Array) return;
        foreach (var e in effs.EnumerateArray())
        {
            if (Str(e, "node") is string n && Has(dt.GetProperty("effectsNotImplemented"), n)) Bad("Unimplemented");
            foreach (var f in dt.GetProperty("flagsNotImplemented").EnumerateArray())
                if (Prop(e, f.GetString()!, out var fv) && fv.ValueKind == JsonValueKind.True) Bad("Unimplemented");
        }
    }

    private void Body(JsonElement obj, string kind)
    {
        var spec = V.GetProperty("abilityKinds").GetProperty(kind);
        Fields(obj, spec.GetProperty("fields"), kind, null, obj, "kind");
        Constraints("ability", obj);
        if (kind == "static") StaticRules(obj);
        if (kind == "costModifier") CostModifierRules(obj);
        // 0.3.22 (manifest `v06.costModifier.abilitySelfSince`): an activated ability's own cost modifier follows the same rules.
        if (kind == "activated" && Prop(obj, "costModifier", out var acm) && acm.ValueKind == JsonValueKind.Object
            && V.TryGetProperty("costModifier", out var cms) && Prop(cms, "abilitySelfSince", out var asn) && int.Parse(asn.GetString()!.Split('.')[1]) <= minor)
            CostModifierRules(acm);
        if (kind == "keyword" && Prop(obj, "costModifier", out var kcm) && kcm.ValueKind == JsonValueKind.Object // D112 (manifest `v06.costModifier.keywordSelfSince`)
            && V.TryGetProperty("costModifier", out var kms) && Prop(kms, "keywordSelfSince", out var ksn) && int.Parse(ksn.GetString()!.Split('.')[1]) <= minor)
            CostModifierRules(kcm);
    }

    /// <summary>E9a: a condition as text: its fields in name order, "k=v" joined by ",".</summary>
    private static string E9aO(JsonElement e) => e.ValueKind == JsonValueKind.Object ? string.Join(",", e.EnumerateObject().OrderBy(p => p.Name, StringComparer.Ordinal).Select(p => p.Name + "=" + p.Value)) : "?";

    /// <summary>0.3.21 (manifest `v06.costModifier.reductionGenericOnly`): a reduction whose mana amount has a coloured or colorless
    /// symbol is Unimplemented. Only for a well-formed amount (the pattern `v06.manaPattern`).</summary>
    private void CostModifierRules(JsonElement a, bool ofCard = false)
    {
        if (!V.TryGetProperty("costModifier", out var spec)) return;
        // 0.3.22 (manifest `countFields`, `countOf`): a counted amount is {mana, per} or {totalManaValue} (else Parameter); its
        // selector's `of` must be `countOf` and its fields among `countFields` (other known selector fields Unimplemented).
        if (Prop(a, "amount", out var amt) && amt.ValueKind == JsonValueKind.Object && Prop(spec, "countFields", out var cf))
        {
            bool per = Prop(amt, "per", out var pe), tmv = Prop(amt, "totalManaValue", out var te);
            if (tmv && (per || Prop(amt, "mana", out _))) Bad("Parameter");
            var known = V.GetProperty("selector").GetProperty("fields");
            foreach (var (on, sel, isPer) in new[] { (per, pe, true), (tmv, te, false) })
            {
                if (!on || sel.ValueKind != JsonValueKind.Object) continue;
                if (Prop(spec, "graveyardCount", out var gc) && InVersion(gc))
                { // E9a (manifest graveyardCount, historic)
                    var hs = spec.GetProperty("historic"); var opt = gc.GetProperty("optional");
                    if (Str(sel, "of") == Str(gc, "of") && isPer && ofCard && Str(sel, "zone") == Str(gc, "zone") && Str(sel, "controller") == Str(gc, "controller")
                        && sel.EnumerateObject().All(p => p.Name is "of" or "zone" or "controller" || Has(opt, p.Name))) continue;
                    if (Prop(sel, Str(hs, "field")!, out _) && (isPer || !Flag(sel, "historic"))) Bad("Unimplemented");
                }
                if (Str(sel, "of") != Str(spec, "countOf")) Bad("Unimplemented");
                foreach (var p in sel.EnumerateObject()) if (!Has(cf, p.Name) && known.TryGetProperty(p.Name, out _)) Bad("Unimplemented");
            }
        }
        if (!Flag(spec, "reductionGenericOnly")) return;
        if (Str(a, "direction") != "reduce" || !Prop(a, "amount", out var am) || am.ValueKind != JsonValueKind.Object) return;
        var m = Str(am, "mana");
        if (m == null || !System.Text.RegularExpressions.Regex.IsMatch(m, V.GetProperty("manaPattern").GetString()!)) return;
        if (System.Text.RegularExpressions.Regex.IsMatch(m, "\\{[WUBRGC]\\}")) Bad("Unimplemented");
    }

    /// <summary>0.3.21 (manifest `v06.manaCostUnimplementedSymbols`, 107.3a): a mana cost holding one of these symbols.</summary>
    private void ManaCostSymbols(JsonElement o)
    {
        if (!V.TryGetProperty("manaCostUnimplementedSymbols", out var syms)) return;
        var mc = Str(o, "manaCost");
        if (mc == null) return;
        if (XOk(mc, "manaCost")) return; // D96 (manifest manaPatternX)
        bool xRead = V.TryGetProperty("manaPatternX", out var mx) && InVersion(mx);
        if (!xRead) foreach (var sym in syms.EnumerateArray()) if (mc.Contains("{" + sym.GetString() + "}", StringComparison.Ordinal)) Bad("Unimplemented");
        if (PhyrexianOk(mc, "manaCost")) return;
        NameSymbols(mc, xOk: xRead);
    }

    /// <summary>D96 (manifest `manaPatternX`): {X} is read here (`where`), from its `since`.</summary>
    private bool XOk(string text, string where) => V.TryGetProperty("manaPatternX", out var x) && InVersion(x) && Has(x.GetProperty("where"), where)
        && System.Text.RegularExpressions.Regex.IsMatch(text, x.GetProperty("pattern").GetString()!);
    /// <summary>D96 (manifest `xAmounts`, 107.3i-m): the amount kind x stands only in the spell of a card, or in an activated ability, whose own cost has {X}; what
    /// `ownCosts` names (an ability or a token made by an effect) never shares it.</summary>
    private void XAmountsO(JsonElement card)
    {
        if (!V.TryGetProperty("xAmounts", out var xa) || !InVersion(xa)) return;
        bool HasX(JsonElement v, bool chosen)
        {
            if (v.ValueKind == JsonValueKind.Array) return v.EnumerateArray().Any(e => HasX(e, chosen));
            if (v.ValueKind != JsonValueKind.Object) return false;
            if (!chosen && Str(v, "kind") == Str(xa, "kind")) return true;
            return v.EnumerateObject().Any(p => HasX(p.Value, chosen && !Has(xa.GetProperty("ownCosts"), p.Name)));
        }
        bool Counters(JsonElement k) => Prop(xa, "countersCost", out var cc) && InVersion(cc) && Str(k, "cost") == Str(cc, "cost") && Prop(k, Str(cc, "field")!, out var n) && PlainX(n); // D102: "remove X counters" chooses X too
        // D103 (107.3f): "you may pay {X}" as a triggered ability resolves chooses X for the rest of that ability
        bool Payment(JsonElement a) => Prop(xa, "payment", out var pm) && InVersion(pm) && Str(a, "kind") == Str(pm, "kind") && Prop(a, "effects", out var fx) && fx.ValueKind == JsonValueKind.Array
            && fx.EnumerateArray().Any(e => Str(e, "node") == Str(pm, "node") && Str(e, Str(pm, "field")!)?.Contains(Str(xa, "symbol")!, StringComparison.Ordinal) == true);
        bool Face(JsonElement c)
        {
            if (c.ValueKind == JsonValueKind.Array) return c.EnumerateArray().Any(Face);
            if (c.ValueKind != JsonValueKind.Object) return false;
            string sym = Str(xa, "symbol")!;
            foreach (var p in c.EnumerateObject())
                if (p.Name == "spell" ? HasX(p.Value, Str(c, "manaCost")?.Contains(sym, StringComparison.Ordinal) == true)
                    : p.Name == "abilities" && p.Value.ValueKind == JsonValueKind.Array ? p.Value.EnumerateArray().Any(a => HasX(a, Str(a, "kind") == "activated" && Prop(a, "costs", out var cs) && cs.ValueKind == JsonValueKind.Array
                        && cs.EnumerateArray().Any(k => Str(k, "amount")?.Contains(sym, StringComparison.Ordinal) == true || Counters(k)) || Payment(a)))
                    : Has(xa.GetProperty("faces"), p.Name) ? Face(p.Value) : HasX(p.Value, false)) return true;
            return false;
        }
        bool Elsewhere(JsonElement v) => v.ValueKind == JsonValueKind.Array ? v.EnumerateArray().Any(Elsewhere) : v.ValueKind == JsonValueKind.Object
            && (Prop(v, "costs", out var cs) && cs.ValueKind == JsonValueKind.Array && Str(v, "kind") != Str(xa, "symbolInCostsOf") && cs.EnumerateArray().Any(k => Str(k, "amount")?.Contains(Str(xa, "symbol")!, StringComparison.Ordinal) == true || Counters(k))
                || v.EnumerateObject().Any(p => Elsewhere(p.Value)));
        if (Elsewhere(card) || Face(card)) Bad("Unimplemented");
    }

    private bool HybridInVersion() => V.TryGetProperty("manaPatternHybrid", out var h) && InVersion(h);
    /// <summary>0.3.45 (C4 review finding): manifest `manaPatternPhyrexian` (from its `since`, only where its `where` names): a whole
    /// mana string the pattern reads holds single-colour Phyrexian symbols the engine accepts there (107.4f, D77).</summary>
    private bool PhyrexianOk(string text, string where) => V.TryGetProperty("manaPatternPhyrexian", out var ph) && InVersion(ph)
        && ph.GetProperty("where").EnumerateArray().Any(w => w.GetString() == where)
        && System.Text.RegularExpressions.Regex.IsMatch(text, ph.GetProperty("pattern").GetString()!);

    /// <summary>0.3.38 (manifest `v06.manaSymbolUnknown`, F1): each symbol of <paramref name="text"/> that neither `manaPattern` nor
    /// (from its `since`) `manaPatternHybrid` reads, and that `manaCostUnimplementedSymbols` doesn't already name, is that cause by
    /// name. True when one was named.</summary>
    private bool NameSymbols(string text, bool xOk = false)
    {
        if (!V.TryGetProperty("manaSymbolUnknown", out var cause)) return false;
        var known = V.TryGetProperty("manaCostUnimplementedSymbols", out var us) ? us.EnumerateArray().Select(x => x.GetString()!).ToHashSet() : new HashSet<string>();
        if (!xOk && V.TryGetProperty("manaPatternX", out var xp) && InVersion(xp)) known.Clear(); // D96: {X} anywhere else is named too
        bool named = false;
        foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(text, "\\{([^}]*)\\}"))
        {
            string tok = m.Groups[1].Value.Trim().ToUpperInvariant(), sym = "{" + tok + "}";
            if (tok.Length == 0 || known.Contains(tok) || System.Text.RegularExpressions.Regex.IsMatch(sym, V.GetProperty("manaPattern").GetString()!)) continue;
            if (HybridInVersion() && System.Text.RegularExpressions.Regex.IsMatch(sym, V.GetProperty("manaPatternHybrid").GetProperty("pattern").GetString()!)) continue;
            Bad(cause.GetString()!); named = true;
        }
        return named;
    }

    private void StaticRules(JsonElement a)
    {
        var node = Str(a, "static");
        if (node == null || !V.GetProperty("staticNodes").TryGetProperty(node, out var rule)) return;
        if (node == "attackCost" && Prop(a, "per", out var per) && !OwnPermanents(per)) Bad("Unimplemented"); // E10: the token $yourPermanents (abilityShapes.tokens)
        // 0.3.45 (manifest v06.staticAmountNodes): an amount object in power/toughness only on these nodes.
        if (V.TryGetProperty("staticAmountNodes", out var san) && !Has(san.GetProperty("nodes"), node))
            foreach (var pf in new[] { "power", "toughness" }) if (Prop(a, pf, out var pv) && pv.ValueKind == JsonValueKind.Object) Bad("Unimplemented");
        // E8a row 2 (manifest v06.ruleStaticWhile): these nodes' `while` is one of the listed conditions, from `since`.
        if (V.TryGetProperty("ruleStaticWhile", out var rsw) && Has(rsw.GetProperty("nodes"), node) && Prop(a, "while", out var rsc)
            && !(InVersion(rsw) && Str(rsc, "condition") is string rcc && Has(rsw.GetProperty("conditions"), rcc))) Bad("Unimplemented");
        if (V.TryGetProperty("equipStatics", out var eqs) && InVersion(eqs) && Prop(eqs.GetProperty("whiles"), node, out var eqw))
        { // E9a (manifest equipStatics)
            string w = Prop(a, "while", out var wv) ? E9aO(wv) : "";
            if (Str(a, "players") != Str(eqs, "players") || !Has(eqw, w) || Str(a, "duration") != eqs.GetProperty("durations")[w == "" ? 0 : 1].GetString() || Prop(a, "zone", out _) || Prop(a, "affected", out _)) Bad("Unimplemented");
        }
        // E8a row 7 (manifest v06.ruleStaticPlayers): the players of a rule static, its durations, the common fields it does not take.
        if (V.TryGetProperty("ruleStaticPlayers", out var rsp) && InVersion(rsp))
        {
            if (Prop(rsp.GetProperty("players"), node, out var rpl) && Str(a, "players") is string rpv && !Has(rpl, rpv)) Bad("Unimplemented");
            if (Prop(rsp.GetProperty("players"), node, out _) && Prop(a, "spells", out var rsv) && rsv.ValueKind == JsonValueKind.Object && Str(rsv, "of") != Str(rsp, "spellsOf")) Bad("Unimplemented");
            if (Prop(rsp.GetProperty("durations"), node, out var rdl) && Str(a, "duration") is string rdv && !Has(rdl, rdv)) Bad("Unimplemented");
            if (Prop(rsp.GetProperty("without"), node, out var rwl) && rwl.EnumerateArray().Any(f => Prop(a, f.GetString()!, out _))) Bad("Unimplemented");
        }
        if (V.TryGetProperty("wholeStatics", out var whs) && InVersion(whs) && Prop(whs.GetProperty("forms"), node, out var whf) && !(Prop(whs, "laterSince", out var whl) && Prop(whl, node, out var whn) && !SinceReached(whn.GetString()!)) && !Fits(whf, a, a)) Bad("Unimplemented"); // D108
        if (V.TryGetProperty("legendRuleAffected", out var lra) && InVersion(lra) && Has(lra.GetProperty("nodes"), node) && !(Prop(a, "affected", out var laf) && LegendGroup(a, laf))) Bad("Unimplemented"); // D104
        if (node == "grantKeyword" && Str(a, "keyword") == "ward" && !Prop(a, "cost", out _)) Bad("Slot"); // 0.3.36: a granted ward names its cost
        if (node == "grantKeyword") ProtectionFrom(a);
        var allowed = rule.GetProperty("allowed"); var required = rule.GetProperty("required");
        foreach (var f in V.GetProperty("abilityKinds").GetProperty("static").GetProperty("fields").EnumerateObject().Select(p => p.Name))
        {
            if (f == "static") continue;
            // 0.3.37 (manifest v06.staticCommonFields, B1): fields every node takes (`zone` among them) are not node parameters.
            if (V.TryGetProperty("staticCommonFields", out var common) ? Has(common, f) : f is "affected" or "duration" or "while") continue;
            if (Prop(a, f, out _) && !Has(allowed, f)) Bad("Slot");
        }
        foreach (var r in required.EnumerateArray())
        {
            if (!Prop(a, r.GetString()!, out var v)) Bad("Slot");
            else if (v.ValueKind == JsonValueKind.Array && v.GetArrayLength() == 0) Bad("Parameter");
        }
        if (Flag(rule, "anyOf") && !allowed.EnumerateArray().Any(f => Prop(a, f.GetString()!, out var v) && v.ValueKind == JsonValueKind.Array && v.GetArrayLength() > 0)) Bad("Slot");
        // AE (manifest staticNodes.<node>.hostAffected): `relation` in affected is implemented only where the node says so.
        if (Prop(a, "affected", out var af) && af.ValueKind == JsonValueKind.Object && af.TryGetProperty("relation", out _)
            && (!Flag(rule, "hostAffected") || (Prop(rule, "hostAffectedSince", out var hs) && int.Parse(hs.GetString()!.Split('.')[1]) > minor))) Bad("Unimplemented"); // 0.3.36: hostAffectedSince
    }

    /// <summary>D104 (manifest v06.legendRuleAffected): the one form of these nodes' `affected`.</summary>
    private bool LegendGroup(JsonElement owner, JsonElement v)
        => V.TryGetProperty("legendRuleAffected", out var lg) && InVersion(lg) && Str(owner, "static") is string n && Has(lg.GetProperty("nodes"), n) && new[] { "of", "mode", "controller" }.All(f => Str(v, f) == Str(lg, f))
            && v.EnumerateObject().All(x => x.Name is "of" or "mode" or "controller" || Has(lg.GetProperty("optional"), x.Name) && (x.Value.ValueKind is JsonValueKind.True or JsonValueKind.False || Strings(x.Value) != null));

    private void Expand(JsonElement kw)
    {
        var k = Str(kw, "keyword");
        if (k == null || !V.GetProperty("keywordExpansions").TryGetProperty(k, out var t)) return;
        if (V.TryGetProperty("grantedKeywordAbility", out var gkp) && Prop(gkp, "printedSince", out var psi) && Prop(psi, k, out var psk) && int.Parse(psk.GetString()!.Split('.')[1]) <= minor) return; // E9b: a printed myriad
        // 0.3.26: a keyword value from a later MINOR (abilityKinds.keyword.fields.keyword.valuesSince) is not expanded in an older file.
        if (Prop(V.GetProperty("abilityKinds").GetProperty("keyword").GetProperty("fields").GetProperty("keyword"), "valuesSince", out var kvs)
            && Prop(kvs, k, out var kv) && int.Parse(kv.GetString()!.Split('.')[1]) > minor) return;
        string costs = Prop(kw, "costs", out var c) ? c.GetRawText() : "[]";
        // 0.3.26: $n is the keyword's number (bushido N; 0 when absent).
        string n = Prop(kw, "n", out var nv) && nv.ValueKind == JsonValueKind.Number ? nv.GetRawText() : "0";
        using var d = JsonDocument.Parse(t.GetString()!.Replace("\"$costs\"", costs).Replace("\"$n\"", n));
        foreach (var a in d.RootElement.EnumerateArray()) Ability(a.Clone(), 1);
    }

    // ---------------------------------------------------------------- fields
    private string? lastWord;

    private void Fields(JsonElement obj, JsonElement specs, string kind, string? condPos, JsonElement owner, string? skip)
    {
        foreach (var p in obj.EnumerateObject()) if (p.Name != skip && (!specs.TryGetProperty(p.Name, out var ps) || !InVersion(ps))) Bad("Structure");
        foreach (var s in specs.EnumerateObject().OrderBy(p => p.Name, StringComparer.Ordinal))
        {
            if (!InVersion(s.Value)) continue;
            // E8a row 9 (creatureOnlySince): neither needed nor allowed when the sibling `types` has no Creature
            bool noncreature = Prop(s.Value, "creatureOnlySince", out var cos) && int.Parse(cos.GetString()!.Split('.')[1]) <= minor
                && Prop(obj, "types", out var tys) && tys.ValueKind == JsonValueKind.Array && !tys.EnumerateArray().Any(t => t.ValueKind == JsonValueKind.String && t.GetString() == "Creature");
            if (!obj.TryGetProperty(s.Name, out var v))
            {
                // 0.3.11 (schema 0.12): "requiredUnless": a required field is excused when the named sibling is present (and in version).
                // 0.3.38: the value may list several siblings with '|' (addMana color: couldProduce|combinations).
                bool excused = Prop(s.Value, "requiredUnless", out var ru) && ru.GetString()!.Split('|')
                    .Any(u => obj.TryGetProperty(u, out _) && specs.TryGetProperty(u, out var us) && InVersion(us));
                if (Flag(s.Value, "required") && !excused && !noncreature) Bad("Structure");
                continue;
            }
            if (noncreature) Bad("Unimplemented");
            Value(s.Name, s.Value, v, kind, condPos, obj);
        }
    }

    private string[]? ValueSet(JsonElement spec)
    {
        if (Str(spec, "valuesFrom") == "subtypes") return Subtypes.EnumerateArray().Select(x => x.GetString()!).ToArray();
        return Prop(spec, "values", out var v) ? v.EnumerateArray().Select(x => x.GetString()!).ToArray() : null;
    }

    private void Value(string name, JsonElement spec, JsonElement v, string kind, string? condPos, JsonElement owner)
    {
        if (v.ValueKind == JsonValueKind.Null) { Bad("Structure"); return; }
        string type = Str(spec, "type")!;
        Prop(spec, "implemented", out var impl);
        int? min = Prop(spec, "min", out var mn) ? mn.GetInt32() : null;
        switch (type)
        {
            case "enum":
                if (v.ValueKind != JsonValueKind.String) { Bad("Structure"); break; }
                if (Prop(spec, "namedSince", out var nms) && Since(nms) && !ValueSet(spec)!.Contains(v.GetString()!) && NamedCounter(v.GetString()!) is bool plain) // batch 7b
                { if (!plain) Bad("Unimplemented"); break; }
                if (!ValueSet(spec)!.Contains(v.GetString()!)
                    || (Prop(spec, "valuesSince", out var vsn) && vsn.TryGetProperty(v.GetString()!, out var vsv) && int.Parse(vsv.GetString()!.Split('.')[1]) > minor))
                    Bad("Vocabulary"); // 0.3.14: valuesSince gates a value to a later schema MINOR
                else if (impl.ValueKind == JsonValueKind.Array && !Has(impl, v.GetString()!)
                         && !(Prop(spec, "implementedSince", out var isn) && Prop(isn, v.GetString()!, out var isv) && int.Parse(isv.GetString()!.Split('.')[1]) <= minor)) Bad("Unimplemented"); // 0.3.46
                break;
            case "int" when Prop(spec, "orXSince", out var oxs) && Since(oxs) && PlainX(v): break; // D102
            case "int":
                if (v.ValueKind != JsonValueKind.Number || !v.TryGetInt32(out int n)) { Bad("Structure"); break; }
                if (min != null && n < min) Bad("Parameter");
                break;
            case "bool": if (v.ValueKind is not (JsonValueKind.True or JsonValueKind.False)) Bad("Structure"); break;
            case "string":
                if (v.ValueKind != JsonValueKind.String) Bad("Structure");
                else if (string.IsNullOrWhiteSpace(v.GetString())) Bad("Parameter");
                break;
            case "mana":
                if (v.ValueKind != JsonValueKind.String) Bad("Structure");
                else if (name == "amount" && XOk(v.GetString()!, "amount")) { } // D96
                else if (name == "cost" && Str(owner, "static") == "attackCost" && PhyrexianOk(v.GetString()!, "attackCost.cost")) { }
                else if (!System.Text.RegularExpressions.Regex.IsMatch(v.GetString()!, V.GetProperty("manaPattern").GetString()!) && !NameSymbols(v.GetString()!)
                    && !(HybridInVersion() && System.Text.RegularExpressions.Regex.IsMatch(v.GetString()!, V.GetProperty("manaPatternHybrid").GetProperty("pattern").GetString()!))) Bad("Parameter");
                break;
            case "chosenColors": // E8b (manifest field type "chosenColors"): exactly one {"chosen": "color"}
                if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() == 0) { Bad("Structure"); break; }
                foreach (var cc in v.EnumerateArray())
                    if (cc.ValueKind == JsonValueKind.String) { if (!Has(spec.GetProperty("values"), cc.GetString()!)) Bad("Vocabulary"); }
                    else if (!(cc.ValueKind == JsonValueKind.Object && cc.EnumerateObject().Count() == 1 && Str(cc, "chosen") == "color")) Bad("Structure");
                if (v.GetArrayLength() != 1 || v[0].ValueKind == JsonValueKind.String) Bad("Unimplemented");
                break;
            case "colorCombos": // 0.3.38 (manifest field type "colorCombos"): a non-empty array of equal-length, non-empty lists of `values`
                if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                {
                    var allowed = ValueSet(spec); int nc = 0, width = -1;
                    foreach (var combo in v.EnumerateArray())
                    {
                        nc++;
                        if (combo.ValueKind != JsonValueKind.Array) { Bad("Structure"); continue; }
                        int w = 0;
                        foreach (var c in combo.EnumerateArray())
                        { w++; if (c.ValueKind != JsonValueKind.String) Bad("Structure"); else if (allowed != null && !allowed.Contains(c.GetString()!)) Bad("Vocabulary"); }
                        if (w == 0 || (width >= 0 && w != width)) Bad("Parameter");
                        width = w;
                    }
                    if (nc == 0) Bad("Parameter");
                }
                break;
            case "strlist":
                {
                    if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                    var set = ValueSet(spec); int len = 0; bool all = true;
                    foreach (var e in v.EnumerateArray())
                    {
                        len++;
                        if (e.ValueKind != JsonValueKind.String) { Bad("Structure"); all = false; continue; }
                        if (set != null && (!set.Contains(Str(spec, "valuesFrom") == "subtypes" ? NormSub(e.GetString()!) : e.GetString()!)
                            || (Prop(spec, "valuesSince", out var svs) && Prop(svs, e.GetString()!, out var svv) && int.Parse(svv.GetString()!.Split('.')[1]) > minor))) Bad("Vocabulary"); // 0.3.37
                        else if (impl.ValueKind == JsonValueKind.Array && !Has(impl, e.GetString()!)
                            && !(Prop(spec, "implementedSince", out var lis) && Prop(lis, e.GetString()!, out var liv) && int.Parse(liv.GetString()!.Split('.')[1]) <= minor)) Bad("Unimplemented"); // E8a row 9
                    }
                    if (all && Flag(spec, "nonEmpty") && len == 0) Bad("Parameter");
                    if (all && Prop(spec, "implLen", out var il) && len > 0 && len != il.GetInt32()) Bad("Unimplemented");
                    break;
                }
            case "object":
                if (v.ValueKind != JsonValueKind.Object) { Bad("Structure"); break; }
                if (Prop(spec, "fields", out var nested)) Fields(v, nested, kind, condPos, v, null);
                if (nested.ValueKind == JsonValueKind.Object && Prop(nested, "spentOn", out _) && Prop(v, "effects", out _) && V.GetProperty("riderEffects").GetProperty("without").EnumerateArray().Any(w => Prop(v, w.GetString()!, out _))) Bad("Unimplemented"); // D97
                break;
            case "riderEffects": // D97 (manifest v06.riderEffects): `least` to `most` effects, each exactly its node, its number (1 or more) and target you
                {
                    if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                    var re = V.GetProperty("riderEffects");
                    bool One(JsonElement x) => x.ValueKind == JsonValueKind.Object && Str(x, "node") is string rn && Prop(re.GetProperty("effects"), rn, out var num) && x.EnumerateObject().Count() == 3
                        && Prop(x, num.GetString()!, out var cnt) && cnt.ValueKind == JsonValueKind.Number && cnt.TryGetInt32(out int ci) && ci >= 1
                        && Prop(x, "target", out var tg) && tg.ValueKind == JsonValueKind.Object && tg.EnumerateObject().Count() == 2 && Str(tg, "of") == "player" && Str(tg, "controller") == Str(re, "target");
                    if (v.GetArrayLength() < re.GetProperty("least").GetInt32() || v.GetArrayLength() > re.GetProperty("most").GetInt32() || !v.EnumerateArray().All(One)) Bad("Unimplemented");
                }
                break;
            case "selector":
                {
                    string pos = Str(spec, "position")!;
                    if (described && pos == "target") { Selector(v, pos, out _); break; } // D127
                    // 0.3.49 (manifest v06.zoneReturns): "this creature or a commander you control", and a zone return's target, ride whole.
                    // E8a row 2 (manifest v06.selfOrAnother): exactly {self: true} and a watcher source with other: true, on the listed events alone.
                    if (pos == "triggerSource" && V.TryGetProperty("selfOrAnother", out var soa) && InVersion(soa) && Has(soa.GetProperty("events"), Str(owner, "on") ?? "") && !Prop(owner, "orOn", out _)
                        && v.ValueKind == JsonValueKind.Object && v.EnumerateObject().Count() == 1 && Prop(v, "anyOf", out var som) && som.ValueKind == JsonValueKind.Array && som.GetArrayLength() == 2
                        && som.EnumerateArray().Count(m => m.ValueKind == JsonValueKind.Object && m.EnumerateObject().Count() == 1 && Flag(m, "self")) == 1
                        && som.EnumerateArray().Any(m => m.ValueKind == JsonValueKind.Object && Str(m, "of") == "permanent" && Flag(m, "other") && m.EnumerateObject().All(x => Has(soa.GetProperty("fields"), x.Name))))
                    { Selector(som.EnumerateArray().First(m => Flag(m, "other")), pos, out _); break; }
                    if (pos == "triggerSource" && V.TryGetProperty("leavesGraveyard", out var lg) && InVersion(lg) && Str(owner, "on") == Str(lg, "event"))
                    { // E9a (manifest leavesGraveyard): judged whole, the zone taken out before the fields are checked
                        if (v.ValueKind != JsonValueKind.Object || Str(v, "of") != Str(lg, "of") || Str(v, "zone") != Str(lg, "zone") || Str(v, "controller") != Str(lg, "controller")
                            || !v.EnumerateObject().All(x => x.Name is "of" or "zone" or "controller" || Has(lg.GetProperty("optional"), x.Name))
                            || !Flag(owner!, "oneOrMore") || Prop(owner, "orOn", out _)) Bad("Unimplemented");
                        else Selector(JsonSerializer.SerializeToElement(v.EnumerateObject().Where(x => x.Name != "zone").ToDictionary(x => x.Name, x => x.Value)), pos, out _);
                        break;
                    }
                    if (pos == "triggerSource" && ZrOn(out var zrs) && ZrSelfOrCommander(v, zrs)) break;
                    if (pos == "target" && kind != null && Str(owner, "node") == "moveZone" && ZrOn(out var zrt) && ZrTargetKind(v, kind, owner, zrt) is string zk)
                    { lastWord = zk == "word" ? ZrWord(v, zrt) : null; break; }
                    if (pos == "target" && kind != null && V.TryGetProperty("perOpponentTarget", out var pot) && InVersion(pot) && Has(pot.GetProperty("kinds"), kind)
                        && Str(owner, "node") == Str(pot, "node") && Canon(v) == Canon(pot.GetProperty("target"))) { lastWord = null; break; } // E9b
                    // E9b (manifest playerSacrifice): exactly that target object, whole
                    if (pos == "target" && kind != null && V.TryGetProperty("playerSacrifice", out var pls) && InVersion(pls) && Has(pls.GetProperty("kinds"), kind)
                        && Str(owner, "node") == Str(pls, "node") && Canon(v) == Canon(pls.GetProperty("target"))) { lastWord = null; break; }
                    var w = Selector(v, pos, out bool ok);
                    // 0.3.21: a selector slot whose `implemented` list is empty is defined but not implemented (cost modifier amounts, part 2).
                    if (ok && spec.TryGetProperty("implemented", out var simp) && simp.ValueKind == JsonValueKind.Array && simp.GetArrayLength() == 0) { Bad("Unimplemented"); break; }
                    // E1: v06.watcherSource: at triggerSource, a selector with of "permanent" and only the listed fields needs no word.
                    var wsrc = V.GetProperty("watcherSource");
                    bool watcher = pos == "triggerSource" && Prop(v, "of", out var wof) && wof.ValueKind == JsonValueKind.String
                        && wof.GetString() == wsrc.GetProperty("of").GetString()
                        && v.EnumerateObject().All(x => Has(wsrc.GetProperty("fields"), x.Name)
                            || (Prop(wsrc, "fieldsSince", out var wfs) && Prop(wfs, x.Name, out var wfv) && int.Parse(wfv.GetString()!.Split('.')[1]) <= minor)); // 0.3.37
                    // manifest v06.amountSource (0.3.42; read here since E9b): dealsDamage's "a source [you / an opponent] control(s)"
                    watcher |= pos == "triggerSource" && V.TryGetProperty("amountSource", out var ams) && InVersion(ams) && Str(owner, "on") == Str(ams, "event") && Prop(owner, "amountAtLeast", out _)
                        && Str(v, "of") == Str(ams, "of") && v.EnumerateObject().All(x => Has(ams.GetProperty("fields"), x.Name));
                    // 0.3.37 (manifest v06.castSource): castSpell's source, a selector over the spell (of, fields, since).
                    watcher |= pos == "triggerSource" && V.TryGetProperty("castSource", out var csr) && int.Parse(csr.GetProperty("since").GetString()!.Split('.')[1]) <= minor
                        && Str(v, "of") == Str(csr, "of") && v.EnumerateObject().All(x => Has(csr.GetProperty("fields"), x.Name));
                    // 0.3.28: v06.triggerTarget: a triggered ability's chosen target needs no word (positions, kinds, of, mode, controller, fields, since).
                    var tt = V.GetProperty("triggerTarget");
                    bool trigTarget = kind != null && Has(tt.GetProperty("positions"), pos) && Has(tt.GetProperty("kinds"), kind)
                        && int.Parse(tt.GetProperty("since").GetString()!.Split('.')[1]) <= minor
                        && TriggerTargetShape(v, tt);
                    // 0.3.35: triggerTarget.implementsAlso: the node's other slot holds the chosen target when the named slot is {self: true}; it
                    // needs no word and sets none (the pairing is the shape).
                    bool alsoTarget = kind != null && Has(tt.GetProperty("kinds"), kind) && int.Parse(tt.GetProperty("since").GetString()!.Split('.')[1]) <= minor
                        && TriggerTargetShape(v, tt) && AlsoSlot(owner, name, tt);
                    if (ok && E7aTarget(v, owner, name, pos, kind, w)) break; // 0.3.53 (triggerListTarget, attachTriggerObject, qualifiedTarget, activatedGroups)
                    if (ok && alsoTarget) break;
                    if (ok && pos == "target" && kind != null && owner is JsonElement dgo && DestroyGroupO(v, Str(dgo, "node"), kind)) { lastWord = "group"; break; } // E9b
                    // Batch 7b (manifest v06.removeKeywordGroup): "[group] lose [keywords]".
                    if (ok && pos == "target" && kind != null && owner is JsonElement rko && Str(rko, "node") == "removeKeyword" && V.GetProperty("removeKeywordGroup") is var rkg
                        && Since(rkg.GetProperty("since")) && Has(rkg.GetProperty("kinds"), kind) && Str(v, "of") == "permanent" && Str(v, "mode") == "each"
                        && v.EnumerateObject().All(x => Has(rkg.GetProperty("fields"), x.Name))) break;
                    // 0.3.37 (manifest v06.triggerGroups, B1): a triggered effect's group target needs no word (of, mode, fields, nodes' MINOR).
                    if (ok && pos == "target" && kind == "triggered" && GroupTarget(v, owner)) break;
                    // 0.3.51 (manifest v06.spellGroups): a spell's group target; its list word is spellGroups.word.
                    if (ok && pos == "target" && kind == "spell" && SpellGroup(v, Str(owner, "node"))) { lastWord = V.GetProperty("spellGroups").GetProperty("word").GetString(); break; }
                    // 0.3.37 (manifest v06.triggerTargetAny): a chosen target of any controller for these nodes (of, mode, fields, since).
                    if (ok && w == null && pos == "target" && kind == "triggered" && V.TryGetProperty("triggerTargetAny", out var tta)
                        && int.Parse(tta.GetProperty("since").GetString()!.Split('.')[1]) <= minor && Str(owner, "node") is string tan && Has(tta.GetProperty("nodes"), tan)
                        && Str(v, "of") is string tao && Has(tta.GetProperty("of"), tao) && Str(v, "mode") == Str(tta, "mode")
                        && v.EnumerateObject().All(x => Has(tta.GetProperty("fields"), x.Name))) break;
                    // 0.3.38 (manifest v06.eachTarget / randomTarget): damage to each [selector], a [selector] chosen at random: no word.
                    if (ok && pos == "target" && kind != null && ModeTarget(v, owner, kind)) break;
                    // 0.3.42 (manifest v06.combatTarget): an attacking / blocking creature chosen as a target of these nodes: no word.
                    if (ok && pos == "target" && kind != null && CombatTarget(v, owner, kind)) break;
                    // 0.3.42 (manifest v06.triggerTarget.graveyardCard): a triggered node's chosen card in your graveyard: no word.
                    if (ok && pos == "target" && kind == "triggered" && GraveyardCard(v, owner)) break;
                    // 0.3.42 (manifest v06.grantAffected): a grantAbility static's affected subtype selector: no word.
                    if (ok && w == null && pos == "staticAffected" && GrantAffected(v, owner)) break;
                    // 0.3.42 (manifest v06.playerAffected): a rule static's affected "you": exactly of + controller as given, for these nodes.
                    if (ok && w == null && pos == "staticAffected" && V.TryGetProperty("playerAffected", out var pa) && InVersion(pa) && Str(owner, "static") is string pst
                        && Has(pa.GetProperty("nodes"), pst) && Str(v, "of") == Str(pa, "of") && Str(v, "controller") == Str(pa, "controller")
                        && v.EnumerateObject().All(x => Has(pa.GetProperty("fields"), x.Name))) break;
                    if (ok && w == null && pos == "staticAffected" && LegendGroup(owner, v)) break; // D104
                    // 0.3.45 (manifest v06.filteredAffected): a modifyPT / grantKeyword / grantAbility static's group "other Samurai creatures
                    // you control": of and mode as given, only `fields`, at least one of `requiredOneOf` non-empty; no word.
                    if (ok && w == null && pos == "staticAffected" && V.TryGetProperty("filteredAffected", out var fa) && InVersion(fa) && Str(owner, "static") is string fst
                        && Has(fa.GetProperty("nodes"), fst) && Str(v, "of") == Str(fa, "of") && Str(v, "mode") == Str(fa, "mode")
                        && v.EnumerateObject().All(x => Has(fa.GetProperty("fields"), x.Name) || Prop(fa, "fieldsSince", out var faf) && Prop(faf, x.Name, out var fav) && int.Parse(fav.GetString()!.Split('.')[1]) <= minor)
                        && (!Prop(v, "state", out var fst2) || Has(fa.GetProperty("stateNodes"), fst) && fst2.ValueKind == JsonValueKind.Array && fst2.GetArrayLength() == 1 && fst2[0].ValueKind == JsonValueKind.String && Has(fa.GetProperty("states"), fst2[0].GetString()!)) // D97
                        && (!Prop(v, "sharesWithHost", out _) || Has(fa.GetProperty("hostNodes"), fst)) // D103
                        && fa.GetProperty("requiredOneOf").EnumerateArray().Any(r => Prop(v, r.GetString()!, out var rv) && rv.ValueKind == JsonValueKind.Array && rv.GetArrayLength() > 0)) break;
                    // 0.3.46 (manifest v06.playerOrPlaneswalker): a dealsDamage recipient "a player or planeswalker", exactly that selector.
                    if (ok && w == null && pos == "damageRecipient" && V.TryGetProperty("playerOrPlaneswalker", out var pp) && InVersion(pp)
                        && Str(pp, "position") == pos && Same(v, pp.GetProperty("selector"))) break;
                    if (ok && w == null && !watcher && !trigTarget && pos is "target" or "staticAffected" or "triggerSource" or "attachment" or "damageRecipient" or "effectSource") Bad("Unimplemented");
                    if (ok && w != null && pos == "target" && kind != null) lastWord = w; // T1: by position, not field name (attach names its chosen target `to`)
                    break;
                }
            case "amount": Amount(v, spec, min); break;
            case "condition": Condition(v, Str(spec, "position") == "nested" ? condPos : Str(spec, "position")); break;
            case "conditions":
                if (v.ValueKind != JsonValueKind.Array) Bad("Structure");
                else foreach (var e in v.EnumerateArray()) Condition(e, condPos);
                break;
            case "costs": Costs(v, kind); break;
            case "additionalCosts": AdditionalCosts(v); break; // 0.3.48 (manifest v06.spellAdditionalCosts)
            case "effects": Effects(v, kind, owner); break;
            case "results": { var keep = lastWord; DiceResultsO(v, kind, owner); lastWord = keep; } break; // 0.3.51 (manifest v06.diceResults)
            case "abilities": // 0.3.27 (manifest type "abilities"): a token's own abilities, judged as a card's
                if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                { var keep = lastWord; foreach (var ab in v.EnumerateArray()) Ability(ab, 0); lastWord = keep; }
                Constraints("card", owner); // E8a row 9: the token loads like a card, so a card's constraints hold for it (equip needs the Equipment subtype)
                break;
            case "ability": // 0.3.37 (C1; manifest field type "ability", 0.3.36 grantAbility): a granted ability, activated or triggered, judged as a card's
                if (v.ValueKind != JsonValueKind.Object) { Bad("Structure"); break; }
                // 0.3.42 (manifest v06.grantedKeywordAbility): from `since`, a keyword ability in `keywords` (its expansion is granted).
                bool gkw = Str(v, "kind") == "keyword" && V.TryGetProperty("grantedKeywordAbility", out var gka) && InVersion(gka)
                           && gka.TryGetProperty("keywords", out var gkl) && gkl.EnumerateArray().Any(x => x.GetString() == Str(v, "keyword"))
                           && (!gka.TryGetProperty("keywordsSince", out var gks) || !gks.TryGetProperty(Str(v, "keyword")!, out var gksv) || int.Parse(gksv.GetString()!.Split('.')[1]) <= minor);
                if (gkw && Str(v, "keyword") == "equip" && !(Prop(owner, "affected", out var gaf) && Prop(gaf, "subtypes", out var gst) && gst.ValueKind == JsonValueKind.Array
                    && gst.EnumerateArray().Any(x => x.ValueKind == JsonValueKind.String && x.GetString() == V.GetProperty("grantedKeywordAbility").GetProperty("equipNeedsAffectedSubtype").GetString()))) { Bad("Unimplemented"); break; } // E9a
                if (gkw && Prop(v, "costModifier", out _)) { Bad("Unimplemented"); break; } // D112
                if (!gkw && Str(v, "kind") is not ("activated" or "triggered")) { Bad("Unimplemented"); break; }
                // 0.3.42 (manifest v06.grantedManaAbility): a granted activated ability whose every effect adds mana (605.1a) from `since`.
                if (Str(v, "kind") == "activated" && Prop(v, "effects", out var gme) && gme.ValueKind == JsonValueKind.Array && gme.GetArrayLength() > 0
                    && gme.EnumerateArray().All(x => Str(x, "node") == "addMana")
                    && !(V.TryGetProperty("grantedManaAbility", out var gma) && InVersion(gma))) { Bad("Unimplemented"); break; }
                { var keep = lastWord; Ability(v, 1); if (WrittenOutEquip(v)) Bad("Unimplemented"); lastWord = keep; }
                break;
            default: Bad("Structure"); break;
        }
    }

    /// <summary>0.3.37 (manifest v06.triggerEffectSequences): the effects' nodes, in order, are a declared sequence from this MINOR on.</summary>
    private bool DeclaredSequence(JsonElement effects)
    {
        if (!V.TryGetProperty("triggerEffectSequences", out var seqs)) return false;
        var nodes = effects.EnumerateArray().Select(e => Str(e, "node")).ToList();
        return seqs.EnumerateArray().Any(q => int.Parse(q.GetProperty("since").GetString()!.Split('.')[1]) <= minor
            && q.GetProperty("effects").EnumerateArray().Select(x => x.GetString()).SequenceEqual(nodes));
    }

    /// <summary>0.3.37 (manifest v06.triggerGroups): <paramref name="v"/> is a group target of <paramref name="owner"/>'s node.</summary>
    private bool GroupTarget(JsonElement v, JsonElement owner)
    {
        if (!V.TryGetProperty("triggerGroups", out var g) || Str(owner, "node") is not string node) return false;
        if (!Prop(g.GetProperty("nodes"), node, out var since) || int.Parse(since.GetString()!.Split('.')[1]) > minor) return false;
        return Str(v, "of") == Str(g, "of") && Str(v, "mode") == Str(g, "mode") && v.EnumerateObject().All(x => Has(g.GetProperty("fields"), x.Name));
    }

    // 0.3.35: slot `name` of effect `e` is triggerTarget.implementsAlso[node].slot and every slot named in its `with` holds that selector.
    private static bool AlsoSlot(JsonElement e, string name, JsonElement tt)
    {
        if (e.ValueKind != JsonValueKind.Object || !Prop(e, "node", out var n) || n.ValueKind != JsonValueKind.String) return false;
        if (!tt.TryGetProperty("implementsAlso", out var ia) || !Prop(ia, n.GetString()!, out var a) || Str(a, "slot") != name) return false;
        return a.GetProperty("with").EnumerateObject().All(w => Prop(e, w.Name, out var wv) && JsonSame(wv, w.Value));
    }
    private static bool JsonSame(JsonElement x, JsonElement y)
        => x.ValueKind == JsonValueKind.Object && y.ValueKind == JsonValueKind.Object
            ? x.EnumerateObject().Count() == y.EnumerateObject().Count() && y.EnumerateObject().All(p => Prop(x, p.Name, out var xv) && JsonSame(xv, p.Value))
            : x.GetRawText() == y.GetRawText();

    // 0.3.28: a selector of v06.triggerTarget's shape (of, mode and controller as given; only the listed fields).
    private static bool TriggerTargetShape(JsonElement v, JsonElement tt)
        => v.ValueKind == JsonValueKind.Object
           && Prop(v, "of", out var tof) && tof.ValueKind == JsonValueKind.String && tof.GetString() == tt.GetProperty("of").GetString()
           && Prop(v, "mode", out var tmd) && tmd.ValueKind == JsonValueKind.String && tmd.GetString() == tt.GetProperty("mode").GetString()
           && Prop(v, "controller", out var tct) && tct.ValueKind == JsonValueKind.String && tct.GetString() == tt.GetProperty("controller").GetString()
           && v.EnumerateObject().All(x => Has(tt.GetProperty("fields"), x.Name));

    // ---------------------------------------------------------------- selector
    private string? Selector(JsonElement s, string position, out bool ok)
    {
        ok = false;
        if (s.ValueKind != JsonValueKind.Object) { Bad("Structure"); return null; }
        int before = bad.Count;
        var fields = V.GetProperty("selector").GetProperty("fields");
        foreach (var p in s.EnumerateObject())
        {
            if (!fields.TryGetProperty(p.Name, out var f) || !InVersion(f)) { Bad("Vocabulary"); continue; } // E1: a field with since
            // 0.3.28: selector.fields.<f>.positionsSince: a position the field joined at a later MINOR is Position before it.
            if (!Has(f.GetProperty("positions"), position)
                || (Prop(f, "positionsSince", out var psn) && Prop(psn, position, out var psv) && int.Parse(psv.GetString()!.Split('.')[1]) > minor)) { Bad("Position"); continue; }
            var val = p.Value; string t = Str(f, "type")!;
            string[]? set = Str(f, "valuesFrom") == "subtypes" ? Subtypes.EnumerateArray().Select(x => x.GetString()!).ToArray()
                : Prop(f, "values", out var vs) && vs.ValueKind == JsonValueKind.Array ? vs.EnumerateArray().Select(x => x.GetString()!).ToArray() : null;
            switch (t)
            {
                case "bool": if (val.ValueKind is not (JsonValueKind.True or JsonValueKind.False)) Bad("Structure"); break;
                case "string":
                    if (val.ValueKind != JsonValueKind.String) Bad("Structure"); else if (string.IsNullOrWhiteSpace(val.GetString())) Bad("Parameter");
                    break;
                case "enum":
                    if (val.ValueKind != JsonValueKind.String) Bad("Structure");
                    else if (!set!.Contains(val.GetString()!)
                             || (Prop(f, "valuesSince", out var fvs) && Prop(fvs, val.GetString()!, out var fvv) && int.Parse(fvv.GetString()!.Split('.')[1]) > minor)) Bad("Vocabulary"); // 0.3.37
                    break;
                case "selector": // 0.3.37 (selector.fields.<f>.sub.position): a nested selector
                    NestedSel(val, f.GetProperty("sub").GetProperty("position")[0].GetString()!);
                    break;
                case "selectors":
                    if (val.ValueKind != JsonValueKind.Array || val.GetArrayLength() < 2) { Bad("Structure"); break; }
                    foreach (var e in val.EnumerateArray()) NestedSel(e, f.GetProperty("sub").GetProperty("position")[0].GetString()!);
                    if (!described && InVersionMinor("describedTargets") && val.EnumerateArray().Any(e => e.ValueKind == JsonValueKind.Object && e.EnumerateObject().Any(m => Has(V.GetProperty("describedTargets").GetProperty("anyOfMemberFields"), m.Name)))) Bad("Unimplemented"); // D127
                    foreach (var e in val.EnumerateArray()) if (e.ValueKind == JsonValueKind.Object && e.EnumerateObject().Any(m => V.GetProperty("selector").GetProperty("fields").TryGetProperty(m.Name, out var mf) && mf.TryGetProperty("sub", out var ms) && ms.ValueKind == JsonValueKind.Object && ms.TryGetProperty("inAnyOfAt", out var at) && !Has(at, position))) Bad("Unimplemented"); // D110: `colorless`, over spells only
                    if (f.ValueKind == JsonValueKind.Object && V.GetProperty("selector").GetProperty("fields").GetProperty("stats").GetProperty("sub").TryGetProperty("inAnyOfStat", out var ist)) // D113
                        foreach (var e in val.EnumerateArray()) if (e.ValueKind == JsonValueKind.Object && Prop(e, "stats", out var est) && est.ValueKind == JsonValueKind.Array && est.EnumerateArray().Any(x => Str(x, "stat") is { } sn && sn == "manaValue" && !Has(ist, sn))) Bad("Unimplemented");
                    break;
                case "enumlist":
                    if (val.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                    if (val.GetArrayLength() == 0) Bad("Parameter");
                    foreach (var e in val.EnumerateArray())
                        if (e.ValueKind == JsonValueKind.Object && Prop(e, "chosen", out _)) ChosenEntry(e, p.Name, position, s); // 0.3.38
                        else if (e.ValueKind != JsonValueKind.String) Bad("Structure");
                        else if (!set!.Contains(Str(f, "valuesFrom") == "subtypes" ? NormSub(e.GetString()!) : e.GetString()!)
                                 || (Prop(f, "valuesSince", out var evs) && Prop(evs, e.GetString()!, out var evv) && int.Parse(evv.GetString()!.Split('.')[1]) > minor)) Bad("Vocabulary"); // 0.3.37
                    break;
                case "stats":
                    if (val.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                    if (val.GetArrayLength() == 0) Bad("Parameter");
                    foreach (var e in val.EnumerateArray())
                    {
                        if (e.ValueKind != JsonValueKind.Object) { Bad("Structure"); continue; }
                        foreach (var q in e.EnumerateObject()) if (q.Name is not ("stat" or "op" or "value")) Bad("Structure");
                        SubEnum(e, "stat", f.GetProperty("sub").GetProperty("stat")); SubEnum(e, "op", f.GetProperty("sub").GetProperty("op"));
                        if (!Prop(e, "value", out var x) || x.ValueKind != JsonValueKind.Number || !x.TryGetInt32(out _)) Bad("Structure");
                    }
                    break;
                case "quantity":
                    if (val.ValueKind != JsonValueKind.Object) { Bad("Structure"); break; }
                    foreach (var q in val.EnumerateObject()) if (q.Name is not ("kind" or "n")) Bad("Structure");
                    SubEnum(val, "kind", f.GetProperty("sub").GetProperty("kind"));
                    if (Prop(val, "n", out var nn)) { if (nn.ValueKind != JsonValueKind.Number || !nn.TryGetInt32(out int nv)) Bad("Structure"); else if (nv < 1) Bad("Parameter"); }
                    break;
            }
        }
        bool nested = V.GetProperty("selector").TryGetProperty("nestedPositions", out var np) && Has(np, position); // 0.3.37
        if (!nested && !Prop(s, "of", out _) && !Prop(s, "self", out _)) Bad("Structure");
        if (bad.Count != before) return null;
        ok = true;
        Constraints("selector", s);
        if (bad.Count != before) { ok = false; return null; }
        if (!(wordOf.TryGetValue(position, out var m) && m.TryGetValue(Canon(s), out var w))) return null;
        // 0.3.47 (manifest v06.targetWordsSince): a word from a later MINOR is no word before it (the selector has no engine shape yet).
        return V.TryGetProperty("targetWordsSince", out var tws) && Prop(tws, w, out var twv) && int.Parse(twv.GetString()!.Split('.')[1]) > minor ? null : w;
    }

    private void NestedSel(JsonElement v, string position)
    {
        if (v.ValueKind != JsonValueKind.Object || !v.EnumerateObject().Any()) { Bad("Structure"); return; }
        Selector(v, position, out _);
    }

    private void SubEnum(JsonElement o, string n, JsonElement set)
    {
        var v = Str(o, n);
        if (v == null) Bad("Structure"); else if (!Has(set, v)) Bad("Vocabulary");
    }

    private static string Canon(JsonElement e)
    {
        if (e.ValueKind == JsonValueKind.Object)
            return "{" + string.Join(",", e.EnumerateObject().OrderBy(p => p.Name, StringComparer.Ordinal).Select(p => JsonSerializer.Serialize(p.Name) + ":" + Canon(p.Value))) + "}";
        if (e.ValueKind == JsonValueKind.Array)
        {
            var items = e.EnumerateArray().Select(Canon).ToList();
            if (e.EnumerateArray().All(x => x.ValueKind is JsonValueKind.String or JsonValueKind.Number)) items.Sort(StringComparer.Ordinal);
            return "[" + string.Join(",", items) + "]";
        }
        return Scalar(e);
    }

    // A scalar by its decoded value, never its raw text: "\u0070layer" is "player" (ruling 9be8fc7 F5).
    private static string Scalar(JsonElement e) => e.ValueKind switch
    {
        JsonValueKind.String => JsonSerializer.Serialize(e.GetString()),
        JsonValueKind.Number => e.TryGetDecimal(out var d) ? d.ToString("G29", System.Globalization.CultureInfo.InvariantCulture) : e.GetDouble().ToString("R", System.Globalization.CultureInfo.InvariantCulture),
        _ => e.GetRawText(),
    };

    // ---------------------------------------------------------------- amount / costs / conditions
    private void Amount(JsonElement v, JsonElement spec, int? min)
    {
        if (v.ValueKind == JsonValueKind.Number)
        {
            if (!v.TryGetInt32(out int n)) Bad("Structure"); else if (min != null && n < min) Bad("Parameter");
            return;
        }
        if (v.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
        if (Prop(spec, "amountObjectSince", out var aos) && int.Parse(aos.GetString()!.Split('.')[1]) > minor) { Bad("Structure"); return; } // 0.3.25
        var k = Str(v, "kind");
        if (k == null) { Bad("Structure"); return; }
        if (!V.GetProperty("amount").GetProperty("kinds").TryGetProperty(k, out var kind) || !InVersion(kind)) { Bad("Vocabulary"); return; }
        if (!Has(kind.GetProperty("positions"), Str(spec, "position")!)) { Bad("Position"); return; }
        if (Prop(kind, "params", out var ps)) Fields(v, ps, "amount", null, v, "kind"); else Fields(v, JsonDocument.Parse("{}").RootElement, "amount", null, v, "kind");
        if (k == "fixed" && Prop(v, "n", out var nv) && nv.ValueKind == JsonValueKind.Number && nv.TryGetInt32(out int fn) && min != null && fn < min) Bad("Parameter");
        // 0.3.25 (manifest kinds[k].countFields/countOf): a counted kind's selector `of` and fields (others Unimplemented).
        if (Prop(kind, "countFields", out var cf) && Prop(v, "of", out var sel) && sel.ValueKind == JsonValueKind.Object)
        {
            if (Str(sel, "of") != Str(kind, "countOf")) Bad("Unimplemented");
            var known = V.GetProperty("selector").GetProperty("fields");
            var more = V.GetProperty("amount").GetProperty("effectCountFieldsSince"); // D99: fields a count takes only as an effect is applied
            foreach (var p in sel.EnumerateObject()) if (!Has(cf, p.Name) && !(Str(spec, "position") == "effect" && Prop(more, p.Name, out var mfs) && Since(mfs)) && known.TryGetProperty(p.Name, out _)) Bad("Unimplemented");
        }
        // 0.3.25: `supportedSince` turns a defined kind on from that MINOR; `implementedPositions` limits where.
        bool supported = Flag(kind, "supported") || (Prop(kind, "supportedSince", out var ss) && int.Parse(ss.GetString()!.Split('.')[1]) <= minor);
        if (!supported) Bad("Unimplemented");
        else if (Prop(kind, "implementedPositions", out var ip) && !Has(ip, Str(spec, "position")!)
            && !(Prop(kind, "implementedPositionsSince", out var ips) && Prop(ips, Str(spec, "position")!, out var ipv) && int.Parse(ipv.GetString()!.Split('.')[1]) <= minor)) Bad("Unimplemented"); // 0.3.45
    }

    /// <summary>0.3.25 (manifest `v06.amount.computedSlots`, `computedOwners`): a computed amount (kind not `fixed`) only in those slots
    /// of those owners (else Unimplemented); `statOf` `of: target` needs a targeted effect or spell targets (else Constraint).</summary>
    private void ComputedAmounts(string kind, JsonElement effects, bool hasTarget)
    {
        var am = V.GetProperty("amount");
        if (!Prop(am, "computedSlots", out var slotsByNode)) return;
        foreach (var e in effects.EnumerateArray())
        {
            var node = Str(e, "node");
            if (node == null || !V.GetProperty("effects").TryGetProperty(node, out var en)) continue;
            foreach (var sl in en.GetProperty("slots").EnumerateObject().OrderBy(x => x.Name, StringComparer.Ordinal))
            {
                if (Str(sl.Value, "type") != "amount" || !Prop(e, sl.Name, out var v) || v.ValueKind != JsonValueKind.Object) continue;
                var k = Str(v, "kind");
                if (k == null || k == "fixed") continue;
                // Only a kind this file's MINOR implements (an earlier file keeps its verdict).
                if (!am.GetProperty("kinds").TryGetProperty(k, out var kd) || !InVersion(kd)
                    || !(Flag(kd, "supported") || (Prop(kd, "supportedSince", out var kss) && int.Parse(kss.GetString()!.Split('.')[1]) <= minor))) continue;
                if (!Has(am.GetProperty("computedOwners"), kind) || !(Prop(slotsByNode, node, out var sls) && Has(sls, sl.Name))) Bad("Unimplemented");
                else if (k == "statOf" && Str(v, "of") == "target" && !hasTarget) Bad("Constraint");
            }
        }
    }

    /// <summary>0.3.48 (manifest v06.spellAdditionalCosts): a spell's additional costs, each a known cost with its params; implemented
    /// when its kind is in `costs`, its fields are among `fields` (plus `cost`), and there are at most `max`.</summary>
    private void AdditionalCosts(JsonElement v)
    {
        if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() == 0) { Bad("Structure"); return; }
        var sac = V.GetProperty("spellAdditionalCosts");
        foreach (var c in v.EnumerateArray())
        {
            var cn = c.ValueKind == JsonValueKind.Object ? Str(c, "cost") : null;
            if (cn == null) { Bad("Structure"); return; }
            if (!V.GetProperty("costs").GetProperty("kinds").TryGetProperty(cn, out var ck) || !InVersion(ck)) { Bad("Vocabulary"); return; }
            int before = bad.Count;
            Fields(c, ck.GetProperty("params"), "cost", null, c, "cost");
            if (bad.Count != before) return;
            if (!Has(sac.GetProperty("costs"), cn) || !c.EnumerateObject().All(x => x.Name == "cost" || Has(sac.GetProperty("fields"), x.Name))) { Bad("Unimplemented"); return; }
        }
        if (v.GetArrayLength() > sac.GetProperty("max").GetInt32()) Bad("Unimplemented");
    }

    private void Costs(JsonElement v, string kind)
    {
        if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); return; }
        var spec = V.GetProperty("abilityKinds").GetProperty(kind);
        int n = 0; bool allImpl = true; var seenKinds = new HashSet<string>(StringComparer.Ordinal);
        foreach (var c in v.EnumerateArray())
        {
            n++;
            if (c.ValueKind != JsonValueKind.Object) { Bad("Structure"); allImpl = false; continue; }
            var cn = Str(c, "cost");
            if (cn == null) { Bad("Structure"); allImpl = false; continue; }
            if (!V.GetProperty("costs").GetProperty("kinds").TryGetProperty(cn, out var ck) || !InVersion(ck)) { Bad("Vocabulary"); allImpl = false; continue; }
            string cpos = kind == "keyword" ? "activated" : kind;
            if (!Has(ck.GetProperty("positions"), cpos) || (spec.GetProperty("costs").GetArrayLength() > 0 && !Has(spec.GetProperty("costs"), cn))) { Bad("Slot"); allImpl = false; continue; }
            int before = bad.Count;
            Fields(c, ck.GetProperty("params"), "cost", null, c, "cost");
            if (ck.GetProperty("objectScope").GetArrayLength() > 0 && Prop(c, "selector", out var cs) && cs.ValueKind == JsonValueKind.Object && bad.Count == before && Canon(cs) != "{\"self\":true}"
                && !(cn == "sacrifice" && kind == "activated" && ZrOn(out var zrc) && ZrSacrificeChosen(cs, zrc))) Bad("Constraint"); // 0.3.49: "Sacrifice a land"
            if (!Has(spec.GetProperty("costsImplemented"), cn)) allImpl = false;
            if (!seenKinds.Add(cn) && Prop(spec, "implementedCostsMax", out _)) allImpl = false;
        }
        if (n == 0) Bad("Structure");
        else if (!allImpl || (Prop(spec, "implementedCostsMax", out var mx) ? n > mx.GetInt32() : n != spec.GetProperty("implementedCosts").GetInt32())) Bad("Unimplemented");
    }

    private void Condition(JsonElement v, string? pos)
    {
        if (v.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
        var cn = Str(v, "condition");
        if (cn == null) { Bad("Structure"); return; }
        if (!V.GetProperty("conditions").GetProperty("kinds").TryGetProperty(cn, out var kind) || !InVersion(kind)) { Bad("Vocabulary"); return; } // 0.3.36: since
        // 0.3.36: positionsSince / supportedSince / anySelectorSince are per-position MINORs.
        bool AtPos(string key) => pos != null && Prop(kind, key, out var m) && m.TryGetProperty(pos, out var mv) && int.Parse(mv.GetString()!.Split('.')[1]) <= minor;
        bool PosLater() => pos != null && Prop(kind, "positionsSince", out var m) && m.TryGetProperty(pos, out _) && !AtPos("positionsSince");
        if (pos != null && (!Has(kind.GetProperty("positions"), pos) || PosLater())) { Bad("Position"); return; }
        int before = bad.Count;
        Fields(v, kind.GetProperty("params"), "condition", pos, v, "condition");
        if (!Flag(kind, "supported") && !AtPos("supportedSince")) { Bad("Unimplemented"); return; }
        if (bad.Count == before && !ConditionShape(cn, v)) { Bad("Unimplemented"); return; } // D119
        if (cn == "controls" && bad.Count == before)
        {
            bool atLeast = !Prop(v, "atLeast", out var al) || (al.TryGetInt32(out int a1) && a1 == 1) || AtPos("atLeastSince"); // 0.3.37
            bool shape = Prop(v, "selector", out var sel) && sel.ValueKind == JsonValueKind.Object && sel.EnumerateObject().Count() == 2
                && Str(sel, "of") == "permanent" && Str(sel, "definition") != null;
            shape |= sel.ValueKind == JsonValueKind.Object && AtPos("anySelectorSince");
            if (!atLeast || !shape) Bad("Unimplemented");
        }
    }

    // ---------------------------------------------------------------- E10: whole effect lists and event references
    /// <summary>Manifest abilityShapes: these effects are one of the listed patterns of this ability kind. A pattern object matches with
    /// exactly the same fields, an array element by element, a string "$..." by the token's meaning (abilityShapes.tokens).</summary>
    private bool AbilityShape(JsonElement v, string kind, JsonElement owner)
        => V.TryGetProperty("abilityShapes", out var sh) && sh.GetProperty("shapes").EnumerateArray().Any(s => InVersion(s) && Str(s, "kind") == kind
            && (kind != "spell" || Str(s, "targets") == (Str(owner, "targets") ?? "none")) && (asMode || !Flag(s, "modeOnly")) && Fits(s.GetProperty("effects"), v, v));
    private static bool Number(JsonElement v, int least) => v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out int n) && n >= least;
    private static bool PlainX(JsonElement v) => Str(v, "kind") == "x" && v.EnumerateObject().Count() == 1;
    /// <summary>$spendOnly and $mixAmount's total: a selector of only these words, each a non-empty array of names (card types: of the manifest's).</summary>
    private bool OnlyOf(JsonElement v, string of, params string[] fields) => Str(v, "of") == of && v.EnumerateObject().All(f => f.Name == "of" || fields.Contains(f.Name) && Strings(f.Value) is { } l
        && l.All(t => f.Name.EndsWith("ubtypes", StringComparison.Ordinal) ? t.Length > 0 : Has(M.GetProperty("cardTypes"), t)));
    private static List<string>? Strings(JsonElement v) => v.ValueKind == JsonValueKind.Array && v.GetArrayLength() > 0 && v.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String)
        ? v.EnumerateArray().Select(x => x.GetString()!).ToList() : null;
    private bool Fits(JsonElement p, JsonElement v, JsonElement all)
    {
        if (p.ValueKind == JsonValueKind.String && p.GetString()!.StartsWith('$'))
        {
            string[] five = { "W", "U", "B", "R", "G" };
            switch (p.GetString())
            {
                case "$n": return Number(v, 1);
                case "$creatureTypes": return Strings(v) is { Count: > 0 } cts && cts.Distinct().Count() == cts.Count && cts.All(t => SubtypeTable.Creature.Contains(t.Replace('\u2019', '\''))); // D106
                case "$nat": return Number(v, 0);
                case "$cardTypes": return Strings(v) is { } cty && cty.Distinct().Count() == cty.Count && cty.All(t => t is not ("Instant" or "Sorcery") && (t == "Planeswalker" || Has(M.GetProperty("cardTypes"), t))); // D108
                case "$name": return v.ValueKind == JsonValueKind.String && v.GetString()!.Trim().Length > 0;
                case "$x": return Str(v, "kind") == "x" && v.EnumerateObject().All(f => f.Name == "kind" || f.Name is "plus" or "times" && Number(f.Value, 1));
                case "$amount": return Number(v, 1) || Str(v, "kind") == "x" && v.EnumerateObject().All(f => f.Name == "kind" || f.Name is "plus" or "times" && Number(f.Value, 1));
                case "$cardFilters": return v.ValueKind == JsonValueKind.Array && v.GetArrayLength() > 0 && v.EnumerateArray().All(f => Str(f, "of") == "card" && f.EnumerateObject().Count() >= 2
                    && f.EnumerateObject().All(x => x.Name == "of" || Strings(x.Value) is { } l && (x.Name == "types" && l.All(t => Has(M.GetProperty("cardTypes"), t)) || x.Name == "subtypes" && l.All(t => t.Length > 0))));
                case "$damageEachAnyOf": return Str(v, "of") == "permanent" && Str(v, "mode") == "each" && v.EnumerateObject().Count() == 3 && Prop(v, "anyOf", out var any) && any.ValueKind == JsonValueKind.Array && any.GetArrayLength() >= 2
                    && any.EnumerateArray().All(m => m.ValueKind == JsonValueKind.Object && m.EnumerateObject().Any() && m.EnumerateObject().All(x => Strings(x.Value) is { } l && (x.Name == "types" && l.All(t => t == "Planeswalker" || Has(M.GetProperty("cardTypes"), t))
                        || x.Name == "subtypes" && l.All(t => t.Length > 0) || x.Name is "keywords" or "notKeywords" && l.All(k => Has(M.GetProperty("keywords"), k)))));
                case "$die": return Number(v, 2);
                case "$generic": return Number(v, 1) || v.ValueKind == JsonValueKind.Object && v.EnumerateObject().Count() == 3 && Str(v, "kind") == "statOf" && Str(v, "of") == "source"
                    && Str(v, "stat") is "power" or "toughness" or "manaValue";
                case "$color": return v.ValueKind == JsonValueKind.String && five.Contains(v.GetString());
                case "$colors": return Strings(v) is { } cs && cs.All(c => c == "C" || five.Contains(c));
                case "$otherColors": return Strings(v) is { } os && os.All(five.Contains) && os.Distinct().Count() == os.Count;
                case "$counter": return v.ValueKind == JsonValueKind.String && (v.GetString() == "p1p1" || NamedCounter(v.GetString()!) == true);
                case "$yourPermanents": return OwnPermanents(v);
                case "$namedCounter": return v.ValueKind == JsonValueKind.String && NamedCounter(v.GetString()!) == true;
                case "$mixColors": return Strings(v) is { Count: >= 2 } ms && ms.All(five.Contains) && ms.Distinct().Count() == ms.Count; // D102
                case "$mixAmount": return Number(v, 1) || Str(v, "kind") == "x" && v.EnumerateObject().All(f => f.Name == "kind" || f.Name is "plus" or "times" && Number(f.Value, 1))
                    || Str(v, "kind") == "count" && v.EnumerateObject().Count() == 2 && Prop(v, "of", out var mc) && OwnPermanents(mc)
                    || Str(v, "kind") == "total" && v.EnumerateObject().Count() == 3 && Str(v, "stat") is "power" or "toughness" or "manaValue" && Prop(v, "of", out var mt) && Str(mt, "of") == "permanent" && mt.EnumerateObject().All(f => f.Name switch
                    { "of" => true, "types" => Strings(f.Value) is { } l && l.All(t => Has(M.GetProperty("cardTypes"), t)), "subtypes" => Strings(f.Value) is { } l && l.All(t => t.Length > 0), "controller" => Str(mt, "controller") is "you" or "opponent", "attacking" => f.Value.ValueKind == JsonValueKind.True, _ => false });
                case "$spendOnly": return Prop(v, "cast", out var sc) && OnlyOf(sc, "spell", "types", "anyTypes", "subtypes", "anySubtypes")
                    && v.EnumerateObject().All(f => f.Name == "cast" || f.Name == "activate" && OnlyOf(f.Value, "permanent", "types", "anyTypes", "subtypes", "anySubtypes"));
                case "$damageEach": { using var dn = JsonDocument.Parse("{\"node\":\"damage\"}"); return v.ValueKind == JsonValueKind.Object && ModeTarget(v, dn.RootElement, "spell") && Str(v, "mode") == "each" && !v.EnumerateObject().Any(p => p.Value.ValueKind == JsonValueKind.Array && p.Value.GetArrayLength() == 0); }
                case "$graveyardCard": return Str(v, "of") == "card" && Str(v, "zone") == "graveyard" && Str(v, "mode") == "target" && v.EnumerateObject().All(f => f.Name is "of" or "zone" or "mode"
                    || f.Name == "controller" && f.Value.ValueKind == JsonValueKind.String && f.Value.GetString() is "you" or "opponent" || f.Name == "types" && Strings(f.Value) is { } gts && gts.All(t => Has(M.GetProperty("cardTypes"), t)));
                case "$keyword": return v.ValueKind == JsonValueKind.String && v.GetString() is string kw && Has(M.GetProperty("keywords"), kw) && !Has(M.GetProperty("ownKeywords"), kw) && !kw.Contains(':') && kw != "ward" && kw is not ("protection" or "landwalk");
                case "$counterRows": return CounterRows(v, all[0]);
                case "$retargetRows": return RetargetRows(v); // D116
                case "$permanentCardInGraveyard": return Str(v, "of") == "card" && Str(v, "zone") == "graveyard" && Str(v, "mode") == "target" && Prop(v, "types", out var pct) != Prop(v, "anyTypes", out var pca)
                    && v.EnumerateObject().All(f => f.Name is "of" or "zone" or "mode" or "types" or "anyTypes" || f.Name == "controller" && Str(v, "controller") is "you" or "opponent")
                    && Strings(pct.ValueKind == JsonValueKind.Array ? pct : pca) is { } pcl && pcl.All(t => t is "Artifact" or "Creature") && pcl.Distinct().Count() == pcl.Count && pcl.Count == (pct.ValueKind == JsonValueKind.Array ? 1 : 2);
                case "$copied": return Canon(v) is "{\"self\":true}" || Str(v, "of") == "permanent" && v.EnumerateObject().Count() == 2 && (Str(v, "relation") == "host" || Str(v, "ref") == "triggerObject"); // D104
                case "$mana": return v.ValueKind == JsonValueKind.String && System.Text.RegularExpressions.Regex.IsMatch(v.GetString()!, V.GetProperty("resolutionPayment").GetProperty("pattern").GetString()!);
                case "$keywords": return Strings(v) is { } gk && gk.Distinct().Count() == gk.Count && gk.All(k => Has(M.GetProperty("keywords"), k) && !Has(M.GetProperty("ownKeywords"), k) && !k.Contains(':') && k is not ("ward" or "protection" or "landwalk"));
                case "$leaves": return v.ValueKind == JsonValueKind.String && v.GetString() is "sacrifice" or "exile";
                default: return false;
            }
        }
        if (p.ValueKind != v.ValueKind) return false;
        if (p.ValueKind == JsonValueKind.Object)
            return p.EnumerateObject().Count() == v.EnumerateObject().Count() && p.EnumerateObject().All(f => Prop(v, f.Name, out var w) && Fits(f.Value, w, all));
        if (p.ValueKind == JsonValueKind.Array)
            return p.GetArrayLength() == v.GetArrayLength() && Enumerable.Range(0, p.GetArrayLength()).All(i => Fits(p[i], v[i], all));
        return Canon(p) == Canon(v);
    }
    /// <summary>Token $yourPermanents (also a static attackCost's `per`).</summary>
    private bool OwnPermanents(JsonElement v)
        => Str(v, "of") == "permanent" && Str(v, "controller") == "you" && v.EnumerateObject().All(f => f.Name switch
        {
            "of" or "controller" => true,
            "types" => Strings(f.Value) is { } ts && ts.All(t => Has(M.GetProperty("cardTypes"), t)),
            "subtypes" => f.Value.ValueKind == JsonValueKind.Array && f.Value.GetArrayLength() > 0 && f.Value.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String ? x.GetString() != ""
                : x.ValueKind == JsonValueKind.Object && x.EnumerateObject().Count() == 1 && Str(x, "chosen") == "creatureType"),
            _ => false,
        });
    /// <summary>Manifest $retargetRows: in order, without overlap, not bound by the die (a number is added to it).</summary>
    private static bool RetargetRows(JsonElement v)
    {
        const string on = "\"target\":{\"mode\":\"target\",\"of\":\"spellOrAbility\",\"withTargets\":true}}", change = "{\"node\":\"chooseNewTargets\"," + on, copy = "{\"newTargets\":\"choose\",\"node\":\"copySpell\"," + on;
        if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() == 0) return false;
        int from = 1;
        for (int i = 0; i < v.GetArrayLength(); i++)
        {
            var r = v[i];
            if (r.ValueKind != JsonValueKind.Object || r.EnumerateObject().Any(f => f.Name is not ("min" or "max" or "effects")) || !Prop(r, "min", out var mn) || !Number(mn, from)) return false;
            if (Prop(r, "max", out var mx)) { if (!Number(mx, mn.GetInt32()) || mx.GetInt32() == int.MaxValue) return false; from = mx.GetInt32() + 1; }
            else if (i != v.GetArrayLength() - 1) return false;
            if (!Prop(r, "effects", out var ef) || Canon(ef) != "[" + change + "]" && Canon(ef) != "[" + change + "," + copy + "]") return false;
        }
        return true;
    }
    private bool CounterRows(JsonElement v, JsonElement roll)
    {
        if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() == 0 || !Prop(roll, "sides", out var sd) || !Number(sd, 2)) return false;
        int sides = sd.GetInt32(), next = 1;
        for (int i = 0; i < v.GetArrayLength(); i++)
        {
            var r = v[i];
            if (r.ValueKind != JsonValueKind.Object || r.EnumerateObject().Any(f => f.Name is not ("min" or "max" or "effects"))) return false;
            if (!Prop(r, "min", out var mn) || !Number(mn, next) || mn.GetInt32() > sides) return false;
            int to = sides;
            if (Prop(r, "max", out var mx)) { if (!Number(mx, mn.GetInt32()) || mx.GetInt32() > sides) return false; to = mx.GetInt32(); }
            else if (i != v.GetArrayLength() - 1) return false;
            next = to + 1;
            if (!Prop(r, "effects", out var ef) || ef.ValueKind != JsonValueKind.Array || ef.GetArrayLength() != 1 || ef[0].ValueKind != JsonValueKind.Object || ef[0].EnumerateObject().Count() != 4
                || Str(ef[0], "node") != "addCounters" || !(Str(ef[0], "kind") is string k && (k == "p1p1" || NamedCounter(k) == true)) || !Prop(ef[0], "count", out var n) || !Number(n, 1)
                || !Prop(ef[0], "target", out var tg) || Canon(tg) != "{\"self\":true}") return false;
        }
        return true;
    }

    /// <summary>Manifest eventReferences: "that much" (eventAmount) and "it" (triggerObject) only where the trigger's event supplies them, in
    /// every version.</summary>
    private void EventReferences(JsonElement effects, string kind, JsonElement owner)
    {
        if (!V.TryGetProperty("eventReferences", out var er)) return;
        bool much = false, it = false, payer = false;
        void Walk(JsonElement x)
        {
            if (x.ValueKind == JsonValueKind.Array) foreach (var y in x.EnumerateArray()) Walk(y);
            if (x.ValueKind != JsonValueKind.Object) return;
            if (Str(x, "kind") == "eventAmount") much = true;
            if (Str(x, "player") == "triggerPlayer") payer = true; // "unless that player pays"
            if (Str(x, "ref") == "triggerObject" || minor >= 30 && Str(x, "kind") == "statOf" && Str(x, "of") == "triggerObject") it = true; // v0.30: "its power"
            foreach (var f in x.EnumerateObject()) if (f.Name != "ability") Walk(f.Value); // a reflexive or token ability has an event of its own
        }
        Walk(effects);
        if (!much && !it && !payer) return;
        if (kind != "triggered") { Bad("Constraint"); return; }
        if (!Prop(owner, "trigger", out var tr) || Str(tr, "on") is not string on) return;
        var events = new List<string> { on };
        if (Prop(tr, "orOn", out var or) && or.ValueKind == JsonValueKind.Array) events.AddRange(or.EnumerateArray().Where(x => x.ValueKind == JsonValueKind.String).Select(x => x.GetString()!));
        bool other = Prop(tr, "partner", out _) || Prop(tr, "source", out var src) && src.ValueKind == JsonValueKind.Object && !Prop(src, "self", out _);
        if (payer && events.Any(x => !er.TryGetProperty("playerEvents", out var pe) || !Has(pe, x))) { Bad("Constraint"); return; }
        if (much && events.Any(x => !Has(er.GetProperty("amountEvents"), x)) || it && (!other || events.Any(x => !Has(er.GetProperty("objectEvents"), x)))) Bad("Constraint");
    }

    // ---------------------------------------------------------------- D127: one effect on a described permanent (manifest v06.describedTargets)
    private bool older, described;
    /// <summary>D134 (manifest v06.modes.effectsSince): in a mode, the table `name` is asked from its own version on, and what an older rule takes is judged as the version before it did.</summary>
    private bool NotInMode(string name, string kind) => asMode && !(ModeSince(name) is { } since && since <= minor && Has(V.GetProperty("modes").GetProperty("effectsKinds"), kind));
    private int? ModeSince(string name) => V.TryGetProperty("modes", out var mo) && Prop(mo, "effectsSince", out var es) && Str(es, name) is { } v ? int.Parse(v.Split('.')[1]) : null;
    private ManifestOracle Older(string name, int since) => new(this) { minor = asMode ? ModeSince(name)!.Value - 1 : since, older = true, asMode = asMode };
    /// <summary>The manifest has a row for this one effect, and no older rule takes it: judged by the older rules alone, as of that MINOR, it is refused.</summary>
    private bool Described(JsonElement v, string kind, JsonElement owner)
    {
        if (older || NotInMode("describedTargets", kind) || !V.TryGetProperty("describedTargets", out var dt) || !InVersion(dt) || v.GetArrayLength() > dt.GetProperty("maxEffects").GetInt32() || v[0].ValueKind != JsonValueKind.Object) return false;
        var e = v[0];
        if (Str(e, "node") is not { } node || !Prop(dt.GetProperty("effects"), node, out var row) || !Prop(e, "target", out var t) || t.ValueKind != JsonValueKind.Object) return false;
        bool self = t.EnumerateObject().Count() == 1 && Flag(t, "self");
        if (!Has(row.GetProperty(self ? "self" : "target"), kind)) return false;
        bool Plain(JsonElement s) => s.EnumerateObject().All(f => f.Name == "stats" || f.Value.ValueKind != JsonValueKind.Array || f.Value.EnumerateArray().All(x => f.Name == "anyOf" ? x.ValueKind == JsonValueKind.Object && Plain(x)
            : x.ValueKind == JsonValueKind.String && (f.Name != "state" || Has(dt.GetProperty("states"), x.GetString()!))));
        if (!self && (Str(t, "of") != Str(dt, "of") || Str(t, "mode") != Str(dt, "mode") || t.EnumerateObject().Any(f => !Has(dt.GetProperty("fields"), f.Name)) || !Plain(t))) return false;
        if (e.EnumerateObject().Any(p => p.Name is not ("node" or "target") && !Has(row.GetProperty("slots"), p.Name) && !(p.Name == "optional" && Has(dt.GetProperty("optional"), kind))
            || Str(p.Value, "kind") is { } ak && Has(dt.GetProperty("notAmounts"), ak))) return false;
        bool In(string slot, string list, bool must) => Prop(e, slot, out var x) ? x.ValueKind == JsonValueKind.String && Has(dt.GetProperty(list), x.GetString()!) : !must;
        if (Has(row.GetProperty("slots"), "kind") && !In("kind", "counterKinds", true) || Has(row.GetProperty("slots"), "duration") && !In("duration", "durations", false)
            || Has(row.GetProperty("slots"), "destination") && !In("destination", "destinations", true) || Str(e, "keyword") is { } kw && Has(dt.GetProperty("notKeywords"), kw)) return false;
        var un = dt.GetProperty("until");
        if (Prop(e, "until", out _) && !(Str(e, "until") is { } us && Has(un.GetProperty("values"), us) && Has(un.GetProperty("kinds"), kind) && Str(e, "destination") == Str(un, "destination"))) return false;
        if (kind == "activated" && Prop(owner, "zone", out _) && !(Str(owner, "zone") is { } z && Has(dt.GetProperty("zones").GetProperty(self ? "self" : "target"), z))) return false;
        if (kind == "triggered" && (Prop(owner, "delayUntil", out _) || Prop(owner, "trigger", out var tr) && Prop(tr, "partner", out _))) return false;
        var was = Older("describedTargets", int.Parse(Str(dt, "since")!.Split('.')[1]));
        was.BuildWords();
        was.Effects(v, kind, owner);
        return was.bad.Count > 0;
    }
    // ---------------------------------------------------------------- D133: one effect on a described group, proliferate and scry in more places (manifest v06.describedGroups)
    private bool Grouped(JsonElement v, string kind, JsonElement owner)
    {
        if (older || NotInMode("describedGroups", kind) || !V.TryGetProperty("describedGroups", out var dg) || !InVersion(dg) || v.GetArrayLength() > dg.GetProperty("maxEffects").GetInt32() || v[0].ValueKind != JsonValueKind.Object) return false;
        var e = v[0]; bool aimed = Prop(e, "target", out var t);
        if (Str(e, "node") is not { } node) return false;
        bool group = aimed && t.ValueKind == JsonValueKind.Object && Str(t, "of") == Str(dg, "of") && Str(t, "mode") == Str(dg, "mode");
        if (!Prop(dg.GetProperty(group ? "effects" : "places"), node, out var row) || !Has(row.GetProperty("kinds"), kind)) return false;
        bool Plain(JsonElement s) => s.EnumerateObject().All(f => f.Name == "stats" || f.Value.ValueKind != JsonValueKind.Array || f.Value.EnumerateArray().All(x => f.Name == "anyOf" ? x.ValueKind == JsonValueKind.Object && Plain(x)
            : x.ValueKind == JsonValueKind.String && (f.Name != "state" || Has(dg.GetProperty("states"), x.GetString()!))));
        if (group) { if (t.EnumerateObject().Any(f => !Has(dg.GetProperty("fields"), f.Name)) || !Plain(t) || Str(t, "controller") is { } c && !Has(dg.GetProperty("controllers"), c) || Prop(t, "other", out _) && !Has(dg.GetProperty("otherIn"), kind)) return false; }
        else if (V.GetProperty("effects").GetProperty(node).GetProperty("slots").TryGetProperty("target", out _) ? !aimed || Canon(t) != "{\"controller\":\"you\",\"of\":\"player\"}" : aimed) return false;
        var slots = row.GetProperty("slots");
        if (e.EnumerateObject().Any(p => p.Name is not ("node" or "target") && !Has(slots, p.Name) || Str(p.Value, "kind") is { } ak && Has(dg.GetProperty("notAmounts"), ak))) return false;
        if (Has(slots, "kind") && !(Str(e, "kind") is { } ck && Has(dg.GetProperty("counterKinds"), ck)) || Prop(e, "duration", out _) && !(Str(e, "duration") is { } du && Has(dg.GetProperty("durations"), du)) || Str(e, "keyword") is { } kw && Has(dg.GetProperty("notKeywords"), kw)) return false;
        if (kind == "activated" && Prop(owner, "zone", out _) && !(Str(owner, "zone") is { } z && Has(dg.GetProperty("zones"), z))) return false;
        if (kind == "triggered" && (Prop(owner, "delayUntil", out _) || Prop(owner, "trigger", out var tr) && Prop(tr, "partner", out _))) return false;
        var was = Older("describedGroups", int.Parse(Str(V.GetProperty("describedTargets"), "since")!.Split('.')[1]));
        was.BuildWords(); was.Effects(v, kind, owner);
        return was.bad.Count > 0;
    }
    // ---------------------------------------------------------------- D132: effects that each work alone, together (manifest v06.composedEffects)
    /// <summary>True: no older rule takes the list, the table takes each effect here and each is taken alone, about one target. False: all that, but two targets that differ. Null: not a list for this rule.</summary>
    private bool? Composed(JsonElement v, string kind, JsonElement owner)
    {
        if (older || NotInMode("composedEffects", kind) || !V.TryGetProperty("composedEffects", out var ce) || !InVersion(ce) || v.GetArrayLength() < ce.GetProperty(asMode ? "minEffectsInMode" : "minEffects").GetInt32() || v.GetArrayLength() > ce.GetProperty("maxEffects").GetInt32()) return null;
        if (asMode && v.GetArrayLength() == 1 && (Described(v, kind, owner) || Grouped(v, kind, owner))) return null; // D127's or D133's own
        if (kind == "triggered" && ce.GetProperty("triggerWithout").EnumerateArray().Any(f => Prop(owner, f.GetString()!, out _) || Prop(owner, "trigger", out var tr) && Prop(tr, f.GetString()!, out _))) return null;
        string? About(JsonElement t)
        {
            if (t.ValueKind != JsonValueKind.Object || Prop(t, "quantity", out _)) return null;
            string c = Canon(t); string? of = Str(t, "of"), mode = Str(t, "mode");
            if (c == "{\"self\":true}") return "self";
            if (Prop(t, "self", out _)) return null;
            if (mode == "target") return of != null && Has(ce.GetProperty("chosen"), of) && !(of == "permanent" && Prop(t, "zone", out _)) ? of : null;
            if (of == "permanent") return mode == "each" ? "group" : Str(t, "ref") == "triggerObject" && t.EnumerateObject().Count() == 2 ? "triggerObject" : null;
            return c switch { "{\"controller\":\"you\",\"of\":\"player\"}" => "you", "{\"mode\":\"each\",\"of\":\"player\"}" => "eachPlayer", "{\"controller\":\"opponent\",\"mode\":\"each\",\"of\":\"player\"}" => "eachOpponent", _ => null };
        }
        var said = new HashSet<string>(StringComparer.Ordinal); var chosen = new List<bool>(); bool mana = false, library = false, others = false, aimed = false; var groups = new List<string>();
        foreach (var e in v.EnumerateArray())
        {
            if (Str(e, "node") is not { } node || !Prop(ce.GetProperty("effects"), node, out var row) || !InVersion(row) || !Has(row.GetProperty("kinds"), kind)) return null;
            string slot = Str(row, "targetSlot")!; JsonElement t = default; // "": the effect has none, and is yours
            if ((slot == "" ? Prop(e, "target", out _) ? null : "you" : Prop(e, slot, out t) ? About(t) : null) is not { } on || !Has(row.GetProperty("on"), on) || Prop(row.GetProperty("onSince"), on, out var os) && minor < int.Parse(os.GetString()!.Split('.')[1])) return null;
            if (e.EnumerateObject().Any(p => p.Name != "node" && p.Name != slot && (!Has(row.GetProperty("slots"), p.Name) || Str(row.GetProperty("slotsSince"), p.Name) is { } ls && minor < int.Parse(ls.Split('.')[1])) || Str(p.Value, "kind") is { } ak && Has(ce.GetProperty("notAmounts"), ak))) return null;
            if (Prop(e, "duration", out var du) && !(du.ValueKind == JsonValueKind.String && Has(ce.GetProperty("durations"), du.GetString()!)) || Str(e, "keyword") == "protection"
                || Has(row.GetProperty("slots"), "destination") && !(Str(e, "destination") is { } de && Has(ce.GetProperty("destinations"), de)) || Has(row.GetProperty("slots"), "attachment") && !(Prop(e, "attachment", out var at) && About(at) == "self")) return null;
            mana |= node == "addMana"; library |= node == Str(ce, "activatedManaNeeds");
            string g = on == "group" ? t.GetRawText() : ""; if (g != "" && groups.Contains(g) && groups[^1] != g && !ce.GetProperty("sameGroupApart").GetBoolean()) return null; groups.Add(g); others |= g != "" && Prop(t, "other", out _); aimed |= on == "permanent";
            chosen.Add(Has(ce.GetProperty("chosen"), on)); if (chosen[^1]) said.Add(Canon(t));
        }
        if (others && aimed && !ce.GetProperty("otherBesideTarget").GetBoolean()) return null;
        if (mana && !library && kind == "activated" || kind == "spell" && said.Count == 0 && Str(owner, "targets") is not (null or "none")) return null;
        int was = int.Parse(Str(V.GetProperty("describedTargets"), "since")!.Split('.')[1]), now = V.TryGetProperty("describedGroups", out var dg) && InVersion(dg) ? int.Parse(Str(dg, "since")!.Split('.')[1]) : was; // older rules: the words of v0.50; each effect alone: those, or v0.52's
        bool Taken(bool old, JsonElement effects, JsonElement of) { var o = old ? Older("composedEffects", was) : new ManifestOracle(this) { minor = now }; o.BuildWords(); o.Effects(effects, kind, of); return o.bad.Count == 0; }
        if (Taken(true, v, owner)) return null;
        int i = 0;
        foreach (var e in v.EnumerateArray())
        {
            bool picks = chosen[i++];
            if (Prop(ce.GetProperty("onlyInList"), kind, out var only) && Has(only, Str(e, "node")!))
            { var f = new ManifestOracle(this) { minor = now }; f.BuildWords(); f.Fields(e, V.GetProperty("effects").GetProperty(Str(e, "node")!).GetProperty("slots"), kind, null, e, "node"); if (f.bad.Count > 0) return null; continue; }
            var alone = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(owner.GetRawText())!;
            alone["effects"] = JsonSerializer.SerializeToElement(new[] { e }); if (kind == "spell" && !picks) alone["targets"] = JsonSerializer.SerializeToElement("none");
            if (!Taken(false, alone["effects"], JsonSerializer.SerializeToElement(alone))) return null;
        }
        return said.Count <= 1;
    }
    private void DescribedEffect(JsonElement e, string kind, JsonElement owner)
    {
        described = true;
        Fields(e, V.GetProperty("effects").GetProperty(Str(e, "node")!).GetProperty("slots"), kind, null, e, "node");
        described = false;
        var t = e.GetProperty("target");
        ComputedAmounts(kind, JsonSerializer.SerializeToElement(new[] { e }), !Flag(t, "self"));
        // a spell's `targets` word says no more than the description
        if (kind == "spell" && !(Str(owner, "targets") is { } w && V.GetProperty("selector").GetProperty("shorthands").GetProperty("target").TryGetProperty(w, out var wj) && JsonSerializer.Deserialize<JsonElement>(wj.GetString()!) is var ws && Str(ws, "mode") == "target" && Str(ws, "of") == "permanent"
            && ws.EnumerateObject().All(f => Prop(t, f.Name, out var tv) && Canon(tv) == Canon(f.Value)))) Bad("Constraint");
    }

    // ---------------------------------------------------------------- effects
    private void Effects(JsonElement v, string kind, JsonElement owner)
    {
        EventReferences(v, kind, owner);
        if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); return; }
        var ak = V.GetProperty("abilityKinds").GetProperty(kind);
        int count = v.GetArrayLength();
        if (count == 0) { Bad("Structure"); return; }
        switch (Composed(v, kind, owner)) { case true: return; case false: Bad("Unimplemented"); return; } // D132 (manifest composedEffects); false: two different targets
        if (Grouped(v, kind, owner)) // D133 (manifest describedGroups)
        {
            described = true; Fields(v[0], V.GetProperty("effects").GetProperty(Str(v[0], "node")!).GetProperty("slots"), kind, null, v[0], "node"); described = false;
            ComputedAmounts(kind, v, false); if (kind == "spell" && Prop(owner, "targets", out var tw) && tw.ToString() != "none") Bad("Constraint");
            return;
        }
        if (Described(v, kind, owner)) { DescribedEffect(v[0], kind, owner); return; } // D127 (manifest describedTargets)
        if (AbilityShape(v, kind, owner)) return; // E10 (manifest abilityShapes): judged whole
        if (kind == "triggered" && V.TryGetProperty("triggerAddManaNot", out var tam)
            && v.EnumerateArray().Any(e => Str(e, "node") == "addMana" && e.EnumerateObject().Any(f => Has(tam, f.Name)))) Bad("Unimplemented"); // E10
        if (V.TryGetProperty("counterThenExile", out var cte) && InVersion(cte) && Has(cte.GetProperty("kinds"), kind) && Canon(v) == Canon(cte.GetProperty("effects")))
        { // E9b (manifest counterThenExile): whole, of exactly that trigger
            if (!Prop(owner, "trigger", out var ctt) || Canon(ctt) != Canon(cte.GetProperty("trigger"))) Bad("Unimplemented");
            return;
        }
        if (AttachThenReflexive(v, kind)) return; // 0.3.42 (manifest v06.attachThenReflexive): Thorin's pair is checked whole
        // 0.3.46 (manifest v06.effectLists): a spell's or triggered ability's list, each effect a listed node.word (checked per effect
        // below, with the spell targets its word needs); the count rules give way to the list's.
        JsonElement el = default, lshapes = default;
        // 0.3.51 (v0.35, E6b): lengths by MINOR (lengthsSince), and a one-effect spell of a `singles` shape is a list of one.
        bool isList = V.TryGetProperty("effectLists", out el) && InVersion(el) && Prop(el.GetProperty("shapes"), kind, out lshapes)
            && (count >= 2 && count <= ListMaxAt(el) || count == 1 && (asMode && kind == "spell" || ListSingle(el, kind, v[0])));
        var lsh = lshapes;
        bool LShape(string key) => Has(lsh, key) && !(Prop(el, "shapesSince", out var lss) && (Prop(lss, kind + ":" + key, out var lsv) || Prop(lss, key, out lsv)) && int.Parse(lsv.GetString()!.Split('.')[1]) > minor);
        // the list as the checker judges it: every effect a listed node.word at this MINOR
        bool trueList = isList && v.EnumerateArray().All(x => x.ValueKind == JsonValueKind.Object && Str(x, "node") is string xn && EffectWordO(xn, x, kind) is string xw && LShape(xn + "." + xw));
        if (asMode && kind == "spell" && !trueList) { Bad("Unimplemented"); return; }
        if (trueList && kind == "triggered" && V.TryGetProperty("triggerListTarget", out var tlm) && InVersion(tlm) // one chosen target in a list (maxPerList)
            && v.EnumerateArray().Count(x => EffectWordO(Str(x, "node")!, x, kind) == Str(tlm, "word")) > tlm.GetProperty("maxPerList").GetInt32()) Bad("Unimplemented");
        var sharedSeen = new HashSet<string>(StringComparer.Ordinal);
        bool afterTable = false;
        var listWords = new List<string?>();
        if (isList) { }
        else if (count > ak.GetProperty("maxEffects").GetInt32()) Bad("Constraint");
        else if ((Prop(ak, "implementedEffectsMax", out var emx) ? count > emx.GetInt32() : count != ak.GetProperty("implementedEffects").GetInt32())
                 && !(kind == "triggered" && DeclaredSequence(v))) Bad("Unimplemented"); // 0.3.37: v06.triggerEffectSequences
        int targeted = 0, index = 0; bool hasTarget = false, sawOptional = false;
        string? spellTargets = Str(owner, "targets");
        string? costKind = null;
        if (kind == "activated" && Prop(owner, "costs", out var cs) && cs.ValueKind == JsonValueKind.Array && cs.GetArrayLength() == 1) costKind = Str(cs[0], "cost");
        foreach (var e in v.EnumerateArray())
        {
            if (e.ValueKind != JsonValueKind.Object) { Bad("Structure"); continue; }
            var node = Str(e, "node");
            if (node == null) { Bad("Structure"); continue; }
            if (!V.GetProperty("effects").TryGetProperty(node, out var en) || !InVersion(en)) { Bad("Vocabulary"); continue; }
            // 0.3.26 (manifest abilityKinds.<kind>.effectsSince): a node legal in this kind from a later MINOR is Slot before it.
            if (!Has(ak.GetProperty("effects"), node)
                || (Prop(ak, "effectsSince", out var esn) && Prop(esn, node, out var esv) && int.Parse(esv.GetString()!.Split('.')[1]) > minor)) { Bad("Slot"); continue; }
            if (InVersionMinor("putBack") && V.GetProperty("putBack") is var pbm && node == Str(pbm, "node") && Has(pbm.GetProperty("kinds"), kind) && e.EnumerateObject().Count() == 4
                && Str(e, "destination") == Str(pbm, "destination") && Prop(e, "count", out var pbc) && pbc.ValueKind == JsonValueKind.Number && pbc.TryGetInt32(out int pbn) && pbn >= 1 && pbn <= pbm.GetProperty("maxCount").GetInt32()
                && Prop(e, "target", out var pbt) && pbt.ValueKind == JsonValueKind.Object && pbt.EnumerateObject().Count() == 4 && pbm.GetProperty("target").EnumerateObject().All(x => Str(pbt, x.Name) == x.Value.GetString())) continue; // E8b
            if (InVersionMinor("describedTargets") && Prop(V.GetProperty("describedTargets").GetProperty("onlyHere"), kind + "." + node, out var dth) && e.EnumerateObject().Any(x => Has(dth, x.Name))) { Bad("Unimplemented"); continue; } // D127
            int before = bad.Count; lastWord = null;
            Fields(e, en.GetProperty("slots"), kind, null, e, "node");
            if (kind == "triggered" && bad.Count == before && ChosenTarget(e, node) is { } ce)
            { // 0.3.53 (manifest v06.triggerListTarget): the ability's one chosen target; in a list its word is `word`, alone it has none
                var tl = V.GetProperty("triggerListTarget");
                if (isList) lastWord = TriggerListTargetOk(e, node, ce, tl) ? Str(tl, "word") : null;
                if (isList || Has(tl.GetProperty("singleNodes"), node)) hasTarget = true;
            }
            if (kind == "spell" && isList && node == "search" && InVersionMinor("triggerListTarget")) lastWord = Str(e, "library"); // 0.3.53 (effectLists.searchTargets)
            // Review f4da175 F2: a search looks for cards (filter `of: card`) and says once where they go (destination or destinations).
            if (node == "search" && (Prop(e, "filter", out var sfl) && Str(sfl, "of") is string sfo && sfo != "card"
                || Prop(e, "destination", out _) == Prop(e, "destinations", out _))) Bad("Unimplemented");
            if (node == "search" && Str(e, "library") == "targetController" && bad.Count == before
                && !(isList && index > 0 && spellTargets != null && Prop(el, "searchTargets", out var srt) && Has(srt, spellTargets))) Bad("Unimplemented");
            index++;
            // 0.3.29 (manifest v06.optionalEffects): kinds implementing each flag; an `ifYouDid` needs an earlier `optional`.
            {
                var oe = V.GetProperty("optionalEffects");
                bool opt = Prop(e, "optional", out var ov) && ov.ValueKind == JsonValueKind.True;
                bool iyd = Prop(e, "ifYouDid", out var iv) && iv.ValueKind == JsonValueKind.True;
                bool iydn = Prop(e, "ifYouDidNot", out var inv) && inv.ValueKind == JsonValueKind.True;
                // 0.3.46 (kindsSince): more kinds from a later MINOR; a spell's flags only inside an effect list.
                bool FlagOk(string f) => (Prop(oe.GetProperty("kinds"), f, out var fk) && Has(fk, kind))
                    || (Prop(oe, "kindsSince", out var ks) && ks.EnumerateObject().Any(x => int.Parse(x.Name.Split('.')[1]) <= minor
                        && Prop(x.Value, f, out var xk) && Has(xk, kind) && (kind != "spell" || isList)));
                if (opt && !FlagOk("optional")) Bad("Unimplemented");
                if (iyd && !sawOptional) Bad("Constraint");
                else if (iyd && !FlagOk("ifYouDid")) Bad("Unimplemented");
                if (iydn && !sawOptional) Bad("Constraint");
                else if (iydn && iyd) Bad("Constraint");
                else if (iydn && !FlagOk("ifYouDidNot")) Bad("Unimplemented");
                if (opt) sawOptional = true;
            }
            // 0.3.37 (manifest v06.counterKindsImplemented, v06.effectSlotKinds): kinds a counter kind or an effect slot is implemented in.
            if (node == "addCounters" && Str(e, "kind") is string ckn && V.TryGetProperty("counterKindsImplemented", out var cki) && Prop(cki, ckn, out var ckv)
                && !Has(ckv.GetProperty("kinds"), kind)) { Bad("Unimplemented"); continue; }
            if (node == "addCounters" && Str(e, "kind") is string nkn && Since(V.GetProperty("namedCounters").GetProperty("since")) && NamedCounter(nkn) == true
                && !Has(V.GetProperty("namedCounters").GetProperty("kinds"), kind)) { Bad("Unimplemented"); continue; } // batch 7b
            if (V.TryGetProperty("effectSlotKinds", out var esk) && Prop(esk, node, out var eskn)
                && eskn.EnumerateObject().Any(x => Prop(e, x.Name, out _) && !Has(x.Value, kind))) { Bad("Unimplemented"); continue; }
            if (bad.Count == before && InVersionMinor("resolutionPayment") && V.GetProperty("resolutionPayment") is var rpm && node == Str(rpm, "node")
                && !(Flag(e, Str(rpm, "needs")!) && System.Text.RegularExpressions.Regex.IsMatch(Str(e, Str(rpm, "field")!) ?? "", Str(rpm, "pattern")!))) { Bad("Unimplemented"); continue; } // E8b
            if (bad.Count == before && InVersionMinor("castFree") && V.GetProperty("castFree") is var cfm && node == Str(cfm, "node")
                && !(Flag(e, Str(cfm, "needs")!) && cfm.GetProperty("together").EnumerateArray().Select(x => Prop(e, x.GetString()!, out _)).Distinct().Count() == 1)) { Bad("Unimplemented"); continue; } // D100
            if (isList && bad.Count == before && InVersionMinor("whenPaid") && V.GetProperty("whenPaid") is var wpm && node == Str(wpm, "node") && !WhenPaidO(e, wpm) && !(InVersionMinor("whenCreated") && Canon(e) == Canon(V.GetProperty("whenCreated").GetProperty("whole")))) { Bad("Unimplemented"); continue; } // E8b
            if (bad.Count == before && InVersionMinor("delayedAfterExile") && V.GetProperty("delayedAfterExile") is var dax && node == Str(dax, "node") && !DelayedO(e, dax)) { Bad("Unimplemented"); continue; } // D99
            if (bad.Count == before && InVersionMinor("lookTop") && V.GetProperty("lookTop") is var lt && node == Str(lt, "node"))
            { // E8b (manifest lookTop)
                var tk = e.GetProperty("take");
                if (tk.GetProperty("upTo").GetInt32() > lt.GetProperty("maxTake").GetInt32() || Str(tk.GetProperty("filter"), "of") != Str(lt, "of")
                    || Has(lt.GetProperty("restsOneCard"), Str(e, "rest")!) && e.GetProperty("count").GetInt32() > 1) { Bad("Unimplemented"); continue; }
            }
            if (bad.Count == before && InVersionMinor("resolutionChoice") && V.GetProperty("resolutionChoice").GetProperty("grant") is var rcg && node == Str(rcg, "node"))
            { // E8b (manifest resolutionChoice.grant)
                bool rcp = Str(e, "keyword") == Str(rcg, "keyword");
                if (rcp != Prop(e, Str(rcg, "param")!, out _)) { Bad("Slot"); continue; }
                if (rcp && (!isList || Prop(e, "keywords", out _))) { Bad("Unimplemented"); continue; }
            }
            // 0.3.49 (manifest v06.zoneReturns): a zone return is judged whole; its later slots exist only there.
            if (node == "moveZone" && bad.Count == before && ZrOn(out var zre) && ZrShape(e, kind, isList, owner, v, zre) is bool zr)
            {
                if (isList) listWords.Add(zr ? lastWord : null);
                if (zr && Prop(e, "target", out var zt) && (ZrTargetKind(zt, kind, e, zre) is "graveyardCard" or "exileUntil" || ZrWord(zt, zre) == ZrAfterWord(zre)))
                { hasTarget = true; if (Prop(ak, "maxTargetedEffects", out var zmt) && ++targeted > zmt.GetInt32()) Bad("Unimplemented"); }
                continue;
            }
            if (node == "moveZone" && bad.Count == before && ZrOn(out _) && (Prop(e, "under", out _) || Prop(e, "until", out _) || Prop(e, "delayUntil", out _))) { Bad("Unimplemented"); continue; }
            // 0.3.27 (manifest abilityKinds.<kind>.effectsImplementedSince): a legal node implemented from a later MINOR is Unimplemented before it.
            if (!isList && !Has(ak.GetProperty("effectsImplemented"), node) // 0.3.48: a list effect is judged by its listed shape (discard)
                || (Prop(ak, "effectsImplementedSince", out var eis) && Prop(eis, node, out var eisv) && int.Parse(eisv.GetString()!.Split('.')[1]) > minor)) { Bad("Unimplemented"); continue; }
            // 0.3.28 (manifest triggerTarget.implements): in those kinds, the node needs a chosen target (triggerTarget's shape) in the named slot.
            {
                var tt = V.GetProperty("triggerTarget");
                bool alsoOk = tt.TryGetProperty("implementsAlso", out var ia) && Prop(ia, node, out var iaa) && Prop(e, Str(iaa, "slot")!, out var iav)
                    && TriggerTargetShape(iav, tt) && AlsoSlot(e, Str(iaa, "slot")!, tt); // 0.3.35
                if (Has(tt.GetProperty("kinds"), kind) && Prop(tt.GetProperty("implements"), node, out var tslot)
                    && !(Prop(e, tslot.GetString()!, out var tsv) && TriggerTargetShape(tsv, tt)) && !alsoOk && AttachTriggerObject(e, kind) == null) { Bad("Unimplemented"); continue; }
            }
            if (isList) listWords.Add(bad.Count != before ? null : Wordless(node) ?? lastWord); // E8b: `choose` has no target
            if (bad.Count == before) EffectIfO(e, kind, trueList, spellTargets); // 0.3.51 (manifest v06.effectIf)
            {
                bool iyd2 = Prop(e, "ifYouDid", out var iv2) && iv2.ValueKind == JsonValueKind.True, iydn2 = Prop(e, "ifYouDidNot", out var inv2) && inv2.ValueKind == JsonValueKind.True;
                if (bad.Count == before && afterTable && (iyd2 && AfterTableForbids("ifYouDid") || iydn2 && AfterTableForbids("ifYouDidNot"))) Bad("Constraint"); // 0.3.51 (diceResults.afterTableForbids)
                afterTable = node == "rollDice" && Prop(e, "results", out _);
            }
            if (bad.Count != before || lastWord == null) continue;
            string w = lastWord;
            // 0.3.51 (manifest effectLists.sameTargetSince): list effects naming the spell's `targets` word share its one target.
            bool sharesTarget = trueList && kind == "spell" && Prop(el, "sameTargetSince", out var sts) && int.Parse(sts.GetString()!.Split('.')[1]) <= minor
                && w == spellTargets && !sharedSeen.Add(w);
            if (w.StartsWith("target", StringComparison.Ordinal) && !sharesTarget && Prop(ak, "maxTargetedEffects", out var mt) && ++targeted > mt.GetInt32()) Bad("Unimplemented");
            bool shape = isList ? ListShape(el, lshapes, node, w, spellTargets) : kind switch
            {
                "spell" => M.GetProperty("spellTriples").EnumerateArray().Any(t => Str(t, "node") == node && Str(t, "target") == w && Str(t, "targets") == (spellTargets ?? "none")),
                "triggered" => V.GetProperty("triggerShapes").TryGetProperty(node, out var ws) && Has(ws, w)
                    && !(V.TryGetProperty("triggerShapesSince", out var tss) && Prop(tss, node + "." + w, out var tsv) && int.Parse(tsv.GetString()!.Split('.')[1]) > minor), // 0.3.30
                "activated" => V.GetProperty("activatedTargets").TryGetProperty(node, out var aws) && Has(aws, w),
                _ => true,
            };
            if (!shape) Bad("Constraint");
            if (w.StartsWith("target", StringComparison.Ordinal)) hasTarget = true;
        }
        // 0.3.46: not every effect a listed shape: the ordinary count rules apply after all.
        if (isList && (listWords.Count != count || listWords.Any(x => x == null)
            || v.EnumerateArray().Zip(listWords).Any(p => !LShape(Str(p.First, "node") + "." + p.Second))))
        {
            if (count > ak.GetProperty("maxEffects").GetInt32()) Bad("Constraint");
            else if (Prop(ak, "implementedEffectsMax", out var emx2) ? count > emx2.GetInt32() : count != ak.GetProperty("implementedEffects").GetInt32()) Bad("Unimplemented");
        }
        ComputedAmounts(kind, v, hasTarget || (spellTargets != null && spellTargets != "none"));
        DiceResultAmountsO(v, false); // 0.3.51 (manifest v06.diceResults.amount)
        if (InVersionMinor("resolutionPayment") && V.GetProperty("resolutionPayment") is var rpl
            && v.EnumerateArray().Count(x => x.ValueKind == JsonValueKind.Object && Str(x, "node") == Str(rpl, "node")) > rpl.GetProperty("maxPerList").GetInt32()) Bad("Unimplemented"); // E8b
        if (InVersionMinor("castFree") && V.GetProperty("castFree") is var cfl
            && v.EnumerateArray().Count(x => x.ValueKind == JsonValueKind.Object && Str(x, "node") == Str(cfl, "node")) > cfl.GetProperty("maxPerList").GetInt32()) Bad("Unimplemented"); // D100
        if (InVersionMinor("resolutionChoice")) ResolutionChoiceO(v, kind);
        if (InVersionMinor("delayedAfterExile") && V.GetProperty("delayedAfterExile") is var dal)
        { // D99 (manifest delayedAfterExile.after): an exile earlier in the list
            bool took = false, lone = false;
            foreach (var e in v.EnumerateArray()) { took |= Str(e, "node") == Str(dal, "after"); lone |= Str(e, "node") == Str(dal, "node") && !took; }
            if (lone) Bad("Unimplemented");
        }
        if (isList && InVersionMinor("whenPaid") && V.GetProperty("whenPaid") is var wpl)
        { // E8b (manifest whenPaid.after): a payment earlier in the list
            var made = InVersionMinor("whenCreated") ? V.GetProperty("whenCreated") : default; // D105 (manifest whenCreated): right after the making of one such token
            bool Created(JsonElement x) => made.ValueKind == JsonValueKind.Object && x.ValueKind == JsonValueKind.Object && Str(x, "node") == Str(made, "node") && Prop(x, "when", out var cw) && Prop(cw, Str(made, "when")!, out _);
            var all = v.EnumerateArray().ToList();
            for (int k = 0; k < all.Count; k++)
                if (Created(all[k]) && !(k > 0 && all[k - 1].ValueKind == JsonValueKind.Object && Str(all[k - 1], "node") == Str(made, "after") && !Prop(all[k - 1], "optional", out _)
                    && (!Prop(all[k - 1], "count", out var tc) || tc.ValueKind == JsonValueKind.Number && tc.GetRawText() == made.GetProperty("count").GetRawText())
                    && Prop(all[k - 1], "subtypes", out var ts) && Strings(ts)?.Contains(Str(made, "subtype")!) == true)) Bad("Unimplemented");
            var nodes = all.Select(x => x.ValueKind == JsonValueKind.Object && !Created(x) ? Str(x, "node") : null).ToList();
            int rx = nodes.IndexOf(Str(wpl, "node")), py = nodes.IndexOf(Str(wpl, "after"));
            if (rx >= 0 && (py < 0 || py > rx)) Bad("Unimplemented");
        }
    }

    /// <summary>E8b (manifest whenPaid; 603.12): exactly `when: {paid: true}` and an ability of one effect: attach this to the trigger object.</summary>
    private static bool WhenPaidO(JsonElement e, JsonElement m)
    {
        static bool Exactly(JsonElement o, params string[] ks) => o.ValueKind == JsonValueKind.Object && o.EnumerateObject().Select(x => x.Name).OrderBy(x => x, StringComparer.Ordinal).SequenceEqual(ks.OrderBy(x => x, StringComparer.Ordinal));
        if (!Exactly(e, "node", "when", "ability")) return false;
        var fx = m.GetProperty("effect"); string flag = Str(m, "when")!, self = Str(fx, "attachment")!;
        if (!Exactly(e.GetProperty("when"), flag) || !Flag(e.GetProperty("when"), flag) || !Exactly(e.GetProperty("ability"), "effects")) return false;
        var l = e.GetProperty("ability").GetProperty("effects");
        if (l.ValueKind != JsonValueKind.Array || l.GetArrayLength() != 1 || !Exactly(l[0], "node", "attachment", "to") || Str(l[0], "node") != Str(fx, "node")) return false;
        var a = l[0].GetProperty("attachment"); var t = l[0].GetProperty("to");
        return Exactly(a, self) && Flag(a, self) && Exactly(t, "of", "ref") && Str(t, "of") == "permanent" && Str(t, "ref") == Str(fx, "to");
    }

    // ---------------------------------------------------------------- 0.3.51 (v0.35, E6b): lists, `if`, results tables
    /// <summary>manifest effectLists.lengthsSince: the longest list at this MINOR (maxEffects when the key is absent).</summary>
    private int ListMaxAt(JsonElement el)
        => Prop(el, "lengthsSince", out var ls) ? ls.EnumerateObject().Where(x => int.Parse(x.Value.GetString()!.Split('.')[1]) <= minor).Select(x => int.Parse(x.Name)).DefaultIfEmpty(0).Max()
            : el.GetProperty("maxEffects").GetInt32();
    /// <summary>manifest effectLists.singles: a one-effect list of a listed node.word, from singlesSince.</summary>
    private bool ListSingle(JsonElement el, string kind, JsonElement e)
        => Prop(el, "singles", out var sg) && Prop(sg, kind, out var sk) && Prop(el, "singlesSince", out var ssn) && int.Parse(ssn.GetString()!.Split('.')[1]) <= minor
            && e.ValueKind == JsonValueKind.Object && Str(e, "node") is string n && Prop(e, "target", out var t) && ListWordO(n, t, kind) is string w && Has(sk, n + "." + w);
    // ---------------------------------------------------------------- 0.3.53 (v0.36, E7a, D87)
    /// <summary>E8b (manifest resolutionChoice): every {"chosen": kind} has one earlier `choose` of its kind in the list; no kind twice.</summary>
    private void ResolutionChoiceO(JsonElement list, string kind)
    {
        var lt = V.GetProperty("lookTop");
        bool Any(JsonElement x) => x.ValueKind == JsonValueKind.Array ? x.EnumerateArray().Any(Any) : x.ValueKind == JsonValueKind.Object && (Prop(x, "chosen", out _) || x.EnumerateObject().Any(p => p.Name is not ("ability" or "abilities") && Any(p.Value)));
        bool Aimed(JsonElement x) => x.ValueKind == JsonValueKind.Array ? x.EnumerateArray().Any(Aimed) : x.ValueKind == JsonValueKind.Object && (Str(x, "mode") == "target" ? Any(x) : x.EnumerateObject().Any(p => p.Name is not ("ability" or "abilities") && Aimed(p.Value)));
        var rc = V.GetProperty("resolutionChoice"); var seen = new HashSet<string>();
        bool Unbound(JsonElement x) => x.ValueKind == JsonValueKind.Array ? x.EnumerateArray().Any(Unbound)
            : x.ValueKind == JsonValueKind.Object && (x.EnumerateObject().Count() == 1 && Str(x, "chosen") is string k ? !seen.Contains(k)
                : x.EnumerateObject().Any(p => p.Name is not ("ability" or "abilities") && Unbound(p.Value)));
        foreach (var e in list.EnumerateArray())
            if (Aimed(e) || Unbound(e) && !(Str(e, "node") == Str(lt, "node") && Has(lt.GetProperty("entryChoiceKinds"), kind)) || (e.ValueKind == JsonValueKind.Object && Str(e, "node") == Str(rc, "node") && Str(e, Str(rc, "field")!) is string c && !seen.Add(c))) { Bad("Unimplemented"); return; }
    }
    /// <summary>E9a (manifest writtenOutEquip, 702.6a).</summary>
    private bool WrittenOutEquip(JsonElement a)
    {
        if (Str(a, "kind") != "activated" || !InVersionMinor("writtenOutEquip")) return false;
        var w = V.GetProperty("writtenOutEquip");
        if (Str(a, "timing") != Str(w, "timing") || !Prop(a, "effects", out var es) || es.ValueKind != JsonValueKind.Array || es.GetArrayLength() != 1 || Str(es[0], "node") != Str(w, "node")) return false;
        string self = Str(w, "attachment")!; var ts = w.GetProperty("to");
        if (!Prop(es[0], "attachment", out var at) || !Flag(at, self)) return false;
        return Prop(es[0], "to", out var to) && new[] { "mode", "of", "controller" }.All(k => Str(to, k) == Str(ts, k)) && Prop(to, "types", out var ty) && Has(ty, Str(ts, "type")!) && ty.GetArrayLength() == 1;
    }
    /// <summary>E9a (manifest selector.chosen.needsChoice): some {"chosen": kind} has no earlier `choose` in its list and no entry choice on its card.</summary>
    private static bool Unchosen(JsonElement card)
    {
        var entry = Prop(card, "abilities", out var abs) && abs.ValueKind == JsonValueKind.Array
            ? abs.EnumerateArray().Where(a => Str(a, "kind") == "replacement" && Prop(a, "instead", out var i) && Str(i, "node") == "choose").Select(a => Str(a.GetProperty("instead"), "choose")!).ToArray() : Array.Empty<string>();
        bool Loose(JsonElement x, IEnumerable<string> known) => x.ValueKind switch
        {
            JsonValueKind.Array => x.EnumerateArray().Select((e, n) => Loose(e, known.Concat(x.EnumerateArray().Take(n).Where(y => Str(y, "node") == "choose").Select(y => Str(y, "choice")!)))).Any(b => b),
            JsonValueKind.Object => Str(x, "chosen") is string k ? !known.Contains(k) : x.EnumerateObject().Any(p => p.Name == "abilities" ? Unchosen(x) : Loose(p.Value, known)),
            _ => false,
        };
        return card.EnumerateObject().Any(p => Loose(p.Value, entry));
    }
    private bool InVersionMinor(string key) => V.TryGetProperty(key, out var k) && InVersion(k);
    /// <summary>manifest triggerListTarget: the selector (a word's own, too) of a triggered effect's chosen target: mode as given, `of` any of
    /// damageOf, only `fields`; null = none.</summary>
    private JsonElement? ChosenTarget(JsonElement e, string node, string slot = "target")
    {
        if (!V.TryGetProperty("triggerListTarget", out var tl) || !InVersion(tl) || slot == "target" && !Has(tl.GetProperty("listNodes"), node)
            || !Prop(e, slot, out var t)) return null;
        if (t.ValueKind == JsonValueKind.String)
        {
            if (!wordOf.TryGetValue("target", out var m) || m.FirstOrDefault(p => p.Value == t.GetString()).Key is not string canon) return null;
            t = JsonDocument.Parse(canon).RootElement;
        }
        return t.ValueKind == JsonValueKind.Object && Str(t, "mode") == Str(tl, "mode") && Str(t, "of") is string of && Has(tl.GetProperty("damageOf"), of)
            && t.EnumerateObject().All(x => Has(tl.GetProperty("fields"), x.Name)) ? t : null;
    }
    /// <summary>What a listed effect on that target may say (of, listCounterKinds, listDurations, listDamageSource, listEventAmount).</summary>
    private static bool TriggerListTargetOk(JsonElement e, string node, JsonElement t, JsonElement tl)
        => (node == "damage" || Has(tl.GetProperty("of"), Str(t, "of")!))
           && !(node == "damage" && (Prop(e, "source", out _) || Prop(e, "amount", out var a) && Str(a, "kind") == "eventAmount"))
           && (node != "addCounters" || Str(e, "kind") is string ck && Has(tl.GetProperty("listCounterKinds"), ck))
           && (node is not ("pump" or "grantKeyword") || !Prop(e, "duration", out _) || Str(e, "duration") is string du && Has(tl.GetProperty("listDurations"), du));
    /// <summary>manifest attachTriggerObject: the slot that names the trigger object ("to": this Equipment goes to it; "attachment": it goes to a
    /// chosen target permanent); null = neither.</summary>
    private string? AttachTriggerObject(JsonElement e, string kind)
    {
        if (!V.TryGetProperty("attachTriggerObject", out var m) || !InVersion(m) || !Has(m.GetProperty("kinds"), kind) || e.ValueKind != JsonValueKind.Object || Str(e, "node") != "attach"
            || !Prop(e, "attachment", out var a) || !Prop(e, "to", out var to)) return null;
        static bool Obj(JsonElement s) => s.ValueKind == JsonValueKind.String ? s.GetString() == "triggerObject"
            : s.ValueKind == JsonValueKind.Object && s.EnumerateObject().Count() == 2 && Str(s, "of") == "permanent" && Str(s, "ref") == "triggerObject";
        bool self = a.ValueKind == JsonValueKind.String ? a.GetString() == "self" : a.ValueKind == JsonValueKind.Object && a.EnumerateObject().Count() == 1 && Prop(a, "self", out var sf) && sf.ValueKind == JsonValueKind.True;
        if (self && Obj(to)) return "to";
        return Obj(a) && ChosenTarget(e, "attach", "to") is { } t && Str(t, "of") == "permanent" ? "attachment" : null;
    }
    /// <summary>A 0.36 target or group that needs no word at this slot; sets lastWord where the shape tables still judge it.</summary>
    private bool E7aTarget(JsonElement v, JsonElement owner, string name, string pos, string? kind, string? w)
    {
        if (Str(owner, "node") is not string node || !InVersionMinor("triggerListTarget")) return false;
        if (kind == "triggered" && node == "attach" && name is "attachment" or "to") return AttachTriggerObject(owner, kind) is string slot && (slot == "attachment" || name == "to");
        if (pos != "target" || name != "target") return false;
        if (kind == "triggered" && ChosenTarget(owner, node) is { } t && !(w != null && Prop(V.GetProperty("triggerShapes"), node, out var ws) && Has(ws, w)))
        {
            var tl = V.GetProperty("triggerListTarget"); bool single = Has(tl.GetProperty("singleNodes"), node);
            if (w == null && !single) return false; // the older triggerTargetAny judges it
            if (node != "damage" && !Has(tl.GetProperty("of"), Str(t, "of")!) || single && !TriggerListTargetOk(owner, node, t, tl)) Bad("Unimplemented");
            return true;
        }
        if (kind != "activated") return false;
        var g = V.GetProperty("activatedGroups");
        if (Has(g.GetProperty("nodes"), node) && Str(v, "of") == Str(g, "of") && Str(v, "mode") == Str(g, "mode") && v.EnumerateObject().All(x => Has(g.GetProperty("fields"), x.Name))) return true;
        var q = V.GetProperty("qualifiedTarget");
        if (!Has(q.GetProperty("nodes"), node) || Str(v, "of") != Str(q, "of") || Str(v, "mode") != Str(q, "mode") || !Prop(v, "types", out var ty) || ty.ValueKind != JsonValueKind.Array || Canon(ty) != Canon(q.GetProperty("types"))
            || v.EnumerateObject().Count() <= 3 || !v.EnumerateObject().All(x => Has(q.GetProperty("fields"), x.Name))
            || w != null && Prop(V.GetProperty("activatedTargets"), node, out var at) && Has(at, w)) return false;
        lastWord = "targetCreature";
        return true;
    }
    /// <summary>D99 (manifest delayedAfterExile): the delayed ability, exactly in its one shape.</summary>
    private static bool DelayedO(JsonElement e, JsonElement spec)
    {
        static bool Only(JsonElement o, params string[] names) => o.ValueKind == JsonValueKind.Object && o.EnumerateObject().Select(p => p.Name).OrderBy(x => x, StringComparer.Ordinal).SequenceEqual(names.OrderBy(x => x, StringComparer.Ordinal));
        var fx = spec.GetProperty("effect"); var ft = fx.GetProperty("target");
        if (!Only(e, "node", "at", "ability") || !Only(e.GetProperty("ability"), "effects")) return false;
        var list = e.GetProperty("ability").GetProperty("effects");
        if (list.ValueKind != JsonValueKind.Array || list.GetArrayLength() != 1 || !Only(list[0], "node", "amount", "target") || Str(list[0], "node") != Str(fx, "node")) return false;
        JsonElement am = list[0].GetProperty("amount"), to = list[0].GetProperty("target");
        return Only(am, "kind", "times") && Str(am, "kind") == Str(fx, "amountKind") && am.GetProperty("times").ValueKind == JsonValueKind.Number && am.GetProperty("times").TryGetInt32(out int n) && n >= 1
            && Only(to, ft.EnumerateObject().Select(p => p.Name).ToArray()) && ft.EnumerateObject().All(p => Str(to, p.Name) == p.Value.GetString());
    }
    /// <summary>D99 (manifest entryReplacements.chooseWord): one word choice, `ifChosen` on the card's own abilities of `kinds` with an offered word, every word used.</summary>
    private bool ChosenWordsO(JsonElement c, JsonElement spec)
    {
        if (c.ValueKind != JsonValueKind.Object) return true;
        string field = Str(spec, "field")!;
        int Deep(JsonElement x) => x.ValueKind == JsonValueKind.Array ? x.EnumerateArray().Sum(Deep) : x.ValueKind == JsonValueKind.Object ? x.EnumerateObject().Sum(p => (p.Name == field ? 1 : 0) + Deep(p.Value)) : 0;
        var own = Prop(c, "abilities", out var ab) && ab.ValueKind == JsonValueKind.Array ? ab.EnumerateArray().Where(a => a.ValueKind == JsonValueKind.Object).ToArray() : Array.Empty<JsonElement>();
        var offers = own.Where(a => Str(a, "kind") == "replacement" && Prop(a, "instead", out var i) && i.ValueKind == JsonValueKind.Object && Str(i, "node") == "choose" && Str(i, "choose") == Str(spec, "choose")).ToArray();
        var gated = own.Where(a => Prop(a, field, out _)).ToArray();
        if (offers.Length > spec.GetProperty("maxPerCard").GetInt32() || gated.Length != Deep(c) || gated.Any(a => !Has(spec.GetProperty("kinds"), Str(a, "kind") ?? ""))) return false;
        if (offers.Length == 0) return gated.Length == 0;
        if (!Prop(offers[0].GetProperty("instead"), "options", out var ops) || ops.ValueKind != JsonValueKind.Array) return false; // `options`: two or more different words
        var words = ops.EnumerateArray().Select(w => w.ValueKind == JsonValueKind.String ? w.GetString() : null).ToArray();
        if (words.Length < 2 || words.Any(string.IsNullOrWhiteSpace) || words.Distinct().Count() != words.Length) return false;
        return gated.All(a => Str(a, field) is string w && words.Contains(w)) && words.All(w => gated.Any(a => Str(a, field) == w));
    }
    /// <summary>E8b: the list word of a node without a target (manifest resolutionChoice, lookTop), or null.</summary>
    private string? Wordless(string? node)
    {
        foreach (var k in new[] { "resolutionChoice", "lookTop", "resolutionPayment", "whenPaid", "delayedAfterExile" }) if (InVersionMinor(k) && node == Str(V.GetProperty(k), "node")) return Str(V.GetProperty(k), "word");
        return null;
    }
    /// <summary>A whole effect's list word: a triggered chosen target's, a search's `library`, else its target's.</summary>
    private string? EffectWordO(string node, JsonElement e, string kind)
    {
        if (Wordless(node) is { } wlw) return wlw; // E8b
        if (InVersionMinor("triggerListTarget"))
        {
            if (kind == "spell" && node == "search") return Str(e, "library");
            if (kind == "triggered" && ChosenTarget(e, node) is { } t) { var tl = V.GetProperty("triggerListTarget"); return TriggerListTargetOk(e, node, t, tl) ? Str(tl, "word") : null; }
        }
        return Prop(e, "target", out var x) ? ListWordO(node, x, kind) : null;
    }
    /// <summary>A list effect's word: a spell's group (manifest spellGroups) is its `word`; a string is itself; a selector, its target word.</summary>
    private string? ListWordO(string node, JsonElement t, string kind)
    {
        if (DestroyGroupO(t, node, kind)) return "group"; // E9b
        if (kind == "spell" && SpellGroup(t, node)) return V.GetProperty("spellGroups").GetProperty("word").GetString();
        if (t.ValueKind == JsonValueKind.String) return t.GetString();
        if (t.ValueKind != JsonValueKind.Object) return null;
        if (ZrOn(out var zr)) return ZrWord(t, zr);
        if (!(wordOf.TryGetValue("target", out var m) && m.TryGetValue(Canon(t), out var w))) return null;
        return V.TryGetProperty("targetWordsSince", out var tws) && Prop(tws, w, out var twv) && int.Parse(twv.GetString()!.Split('.')[1]) > minor ? null : w;
    }
    /// <summary>E9b (manifest destroyGroup): a triggered `destroy` of a group: of, mode as given; only `fields`.</summary>
    private bool DestroyGroupO(JsonElement t, string? node, string? kind)
        => node == "destroy" && kind != null && V.TryGetProperty("destroyGroup", out var g) && InVersion(g) && Has(g.GetProperty("kinds"), kind)
            && t.ValueKind == JsonValueKind.Object && Str(t, "of") == "permanent" && Str(t, "mode") == "each" && t.EnumerateObject().All(x => Has(g.GetProperty("fields"), x.Name));
    /// <summary>manifest spellGroups: a spell's node in `nodes` on a group (of, mode as given; only `fields`), from `since`.</summary>
    private bool SpellGroup(JsonElement t, string? node)
        => V.TryGetProperty("spellGroups", out var g) && InVersion(g) && node != null && Has(g.GetProperty("nodes"), node)
            && t.ValueKind == JsonValueKind.Object && Str(t, "of") == Str(g, "of") && Str(t, "mode") == Str(g, "mode")
            && t.EnumerateObject().All(x => Has(g.GetProperty("fields"), x.Name));
    private bool AfterTableForbids(string flag) => V.TryGetProperty("diceResults", out var dr) && InVersion(dr) && Prop(dr, "afterTableForbids", out var af) && Has(af, flag);
    /// <summary>manifest effectIf: an effect's `if` in a list of these kinds only; each condition's required and forbidden fields; `is`
    /// with needsSpellTargets wants a spell with targets.</summary>
    private void EffectIfO(JsonElement e, string kind, bool trueList, string? spellTargets)
    {
        if (!Prop(e, "if", out var c) || c.ValueKind != JsonValueKind.Object) return;
        var ei = V.GetProperty("effectIf");
        if (!Has(ei.GetProperty("kinds"), kind) || (Flag(ei, "listOnly") && !trueList)) { Bad("Unimplemented"); return; }
        if (!Prop(ei.GetProperty("conditions"), Str(c, "condition") ?? "", out var cs)) { Bad("Structure"); return; }
        if (cs.GetProperty("required").EnumerateArray().Any(f => !Prop(c, f.GetString()!, out _)) || cs.GetProperty("forbidden").EnumerateArray().Any(f => Prop(c, f.GetString()!, out _)))
        { Bad("Structure"); return; }
        if (Flag(cs, "needsSpellTargets") && (kind != "spell" || spellTargets == null || spellTargets == "none")) Bad("Constraint");
    }
    /// <summary>manifest diceResults: a rollDice `results` table (the checker's order: the first failure decides).</summary>
    private void DiceResultsO(JsonElement v, string? kind, JsonElement owner)
    {
        if (v.ValueKind != JsonValueKind.Array || v.GetArrayLength() == 0) { Bad("Structure"); return; }
        var dr = V.GetProperty("diceResults");
        if (kind == null || !Has(dr.GetProperty("kinds"), kind)) { Bad("Unimplemented"); return; }
        int sides = Prop(owner, "sides", out var sd) && sd.TryGetInt32(out int sv) ? sv : 0;
        if (Prop(owner, "count", out var cn) && cn.TryGetInt32(out int cv) && cv > dr.GetProperty("maxDice").GetInt32()) { Bad("Unimplemented"); return; }
        var rowSpec = V.GetProperty("effects").GetProperty("rollDice").GetProperty("slots").GetProperty("results").GetProperty("fields");
        var ak = V.GetProperty("abilityKinds").GetProperty(kind);
        var lsh = V.GetProperty("effectLists").GetProperty("shapes").GetProperty(kind);
        var ranges = new List<(int Min, int Max)>();
        foreach (var row in v.EnumerateArray())
        {
            if (row.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
            if (row.EnumerateObject().Any(p => !Prop(rowSpec, p.Name, out _))) { Bad("Structure"); return; }
            if (!Prop(row, "min", out var mn) || !mn.TryGetInt32(out int min) || !Prop(row, "effects", out var ef) || ef.ValueKind != JsonValueKind.Array) { Bad("Structure"); return; }
            int? max = Prop(row, "max", out var mx) ? (mx.TryGetInt32(out int mxv) ? mxv : -1) : null;
            if (min < 1 || max is < 1) { Bad("Parameter"); return; }
            if (max is int m0 && m0 < min) { Bad("Constraint"); return; }
            if (min > sides || max > sides) { Bad("Constraint"); return; }
            int hi = max ?? int.MaxValue;
            if (ranges.Any(r => min <= r.Max && r.Min <= hi)) { Bad("Constraint"); return; }
            ranges.Add((min, hi));
            int n = ef.GetArrayLength();
            if (n == 0 || n > dr.GetProperty("maxRowEffects").GetInt32()) { Bad("Unimplemented"); return; }
            foreach (var e in ef.EnumerateArray())
            {
                if (e.ValueKind != JsonValueKind.Object || Str(e, "node") is not string node) { Bad("Structure"); return; }
                if (!V.GetProperty("effects").TryGetProperty(node, out var en) || !InVersion(en)) { Bad("Vocabulary"); return; }
                if (!Has(ak.GetProperty("effects"), node)) { Bad("Slot"); return; }
                int b = bad.Count; var keep = lastWord;
                Fields(e, en.GetProperty("slots"), kind, null, e, "node");
                lastWord = keep;
                if (bad.Count != b) return;
                if (node == "rollDice") { Bad("Unimplemented"); return; }
                if (e.EnumerateObject().Any(p => p.Name is "ifYouDid" or "ifYouDidNot" or "if" && !Has(dr.GetProperty("rowFlags"), p.Name))) { Bad("Unimplemented"); return; }
                string? w = Prop(e, "target", out var t) ? ListWordO(node, t, kind) : null;
                bool listed = w != null && Has(lsh, node + "." + w) && !(Prop(V.GetProperty("effectLists"), "shapesSince", out var lss) && (Prop(lss, kind + ":" + node + "." + w, out var lsv) || Prop(lss, node + "." + w, out lsv))
                    && int.Parse(lsv.GetString()!.Split('.')[1]) > minor);
                if (w == null || (Str(dr, "rowTargets") == "none" && w.StartsWith("target", StringComparison.Ordinal)) || !listed) { Bad("Unimplemented"); return; }
            }
            ComputedAmounts(kind, ef, false);
            DiceResultAmountsO(ef, true);
        }
    }
    /// <summary>manifest diceResults.amount (706.2): that amount kind needs a roll of one die before it in the same effects, or the
    /// table's row it is in.</summary>
    private void DiceResultAmountsO(JsonElement effects, bool inRow)
    {
        if (V.TryGetProperty("destroyGroup", out var dg) && InVersion(dg))
        { // E9b: that amount kind needs an earlier destroy of a group in the same effects
            bool did = false;
            foreach (var e in effects.EnumerateArray())
            {
                if (e.ValueKind != JsonValueKind.Object) continue;
                if (!did && e.EnumerateObject().Any(p => p.Value.ValueKind == JsonValueKind.Object && Str(p.Value, "kind") == Str(dg, "amount"))) Bad("Constraint");
                if (Prop(e, "target", out var dt) && DestroyGroupO(dt, Str(e, "node"), "triggered")) did = true;
            }
        }
        if (!V.TryGetProperty("diceResults", out var dr) || !InVersion(dr)) return;
        string k = dr.GetProperty("amount").GetString()!;
        int maxDice = dr.GetProperty("maxDice").GetInt32();
        bool IsK(JsonElement x) => x.ValueKind == JsonValueKind.Object && Str(x, "kind") == k;
        bool rolled = inRow;
        foreach (var e in effects.EnumerateArray())
        {
            if (e.ValueKind != JsonValueKind.Object) continue;
            bool uses = e.EnumerateObject().Any(p => IsK(p.Value)) || (Prop(e, "if", out var c) && c.ValueKind == JsonValueKind.Object && c.EnumerateObject().Any(p => IsK(p.Value)));
            if (uses && !rolled) Bad("Constraint");
            if (Str(e, "node") == "rollDice") rolled = !(Prop(e, "count", out var cn) && cn.TryGetInt32(out int cv) && cv > maxDice);
        }
    }

    /// <summary>0.3.46 (manifest v06.effectLists): a list effect's node.word is listed, and a targeted word needs the spell's
    /// `targets` the manifest names for it (`spellTargets`); an untargeted word needs none.</summary>
    private static bool ListShape(JsonElement el, JsonElement shapes, string node, string w, string? spellTargets)
    {
        string key = node + "." + w;
        if (!Has(shapes, key)) return true; // judged by the count rules after the loop
        if (node == "search" || w == "target") return true; // 0.3.53: judged above (effectLists.searchTargets, triggerListTarget)
        if (Prop(el, "spellTargets", out var st) && Prop(st, key, out var need)) return spellTargets == need.GetString();
        return !w.StartsWith("target", StringComparison.Ordinal);
    }

    // ---------------------------------------------------------------- 0.3.49 (manifest v06.zoneReturns, D84): zone returns
    private bool ZrOn(out JsonElement zr) => V.TryGetProperty("zoneReturns", out zr) && InVersion(zr);
    private static string ZrAfterWord(JsonElement zr) => Str(zr.GetProperty("returnMoved"), "after")!.Split('.')[1];
    private static string ZrMovedWord(JsonElement zr) => Str(zr.GetProperty("returnMoved"), "shape")!.Split('.')[1];
    /// <summary>"any number": a quantity of exactly {kind: k}, k listed in targetQuantity.kinds (no `n`).</summary>
    private static bool ZrAnyNumber(JsonElement q, JsonElement zr) => q.ValueKind == JsonValueKind.Object && q.EnumerateObject().Count() == 1
        && Str(q, "kind") is string k && Has(zr.GetProperty("targetQuantity").GetProperty("kinds"), k);
    /// <summary>The target word of a selector, an "any number" quantity left out (the word a spell's list names).</summary>
    private string? ZrWord(JsonElement t, JsonElement zr)
    {
        if (t.ValueKind != JsonValueKind.Object) return null;
        string c = Canon(t);
        if (Prop(t, "quantity", out var q) && ZrAnyNumber(q, zr))
        {
            var o = new System.Text.Json.Nodes.JsonObject();
            foreach (var p in t.EnumerateObject()) if (p.Name != "quantity") o[p.Name] = System.Text.Json.Nodes.JsonNode.Parse(p.Value.GetRawText());
            using var d = JsonDocument.Parse(o.ToJsonString());
            c = Canon(d.RootElement);
        }
        if (!(wordOf.TryGetValue("target", out var m) && m.TryGetValue(c, out var w))) return null;
        return V.TryGetProperty("targetWordsSince", out var tws) && Prop(tws, w, out var twv) && int.Parse(twv.GetString()!.Split('.')[1]) > minor ? null : w;
    }
    /// <summary>A card in your graveyard (the entry graveyardCard.shape names), with an optional `anyOf` of at least two non-empty members
    /// over anyOfMemberFields.</summary>
    private bool ZrGraveyardCard(JsonElement t, JsonElement zr)
    {
        var gc = zr.GetProperty("graveyardCard");
        var g = V; foreach (var part in Str(gc, "shape")!.Split('.')) g = g.GetProperty(part);
        if (t.ValueKind != JsonValueKind.Object) return false;
        foreach (var k in new[] { "of", "mode", "controller", "zone" }) if (Str(t, k) != Str(g, k)) return false;
        foreach (var p in t.EnumerateObject())
        {
            if (Has(g.GetProperty("fields"), p.Name)) continue;
            if (p.Name != "anyOf" || p.Value.ValueKind != JsonValueKind.Array || p.Value.GetArrayLength() < 2) return false;
            if (!p.Value.EnumerateArray().All(mm => mm.ValueKind == JsonValueKind.Object && mm.EnumerateObject().Any()
                && mm.EnumerateObject().All(x => Has(gc.GetProperty("anyOfMemberFields"), x.Name)))) return false;
        }
        return true;
    }
    private bool ZrOfModeFields(JsonElement t, JsonElement spec) => t.ValueKind == JsonValueKind.Object && Str(t, "of") == Str(spec, "of")
        && (!Prop(spec, "mode", out _) || Str(t, "mode") == Str(spec, "mode")) && (!Prop(spec, "controller", out _) || Str(t, "controller") == Str(spec, "controller"))
        && t.EnumerateObject().All(x => Has(spec.GetProperty("fields"), x.Name) && !(Prop(spec, "fieldsSince", out var fs) && Prop(fs, x.Name, out var fv) && !Since(fv)));
    private bool ZrSacrificeChosen(JsonElement sel, JsonElement zr) => ZrOfModeFields(sel, zr.GetProperty("sacrificeChosen"));
    private static bool ZrSelfOrCommander(JsonElement v, JsonElement zr)
    {
        var want = zr.GetProperty("triggerSourceAnyOf").GetProperty("members");
        if (v.ValueKind != JsonValueKind.Object || v.EnumerateObject().Count() != 1 || !Prop(v, "anyOf", out var ao) || ao.ValueKind != JsonValueKind.Array
            || ao.GetArrayLength() != want.GetArrayLength()) return false;
        return ao.EnumerateArray().Select(Canon).OrderBy(x => x, StringComparer.Ordinal).SequenceEqual(want.EnumerateArray().Select(Canon).OrderBy(x => x, StringComparer.Ordinal));
    }
    /// <summary>Which zone-return target this is: graveyardCard, self, word (the blink's two words) or exileUntil; null: none.</summary>
    private string? ZrTargetKind(JsonElement t, string kind, JsonElement effect, JsonElement zr)
    {
        if (t.ValueKind != JsonValueKind.Object) return null;
        if (ZrGraveyardCard(t, zr)) return "graveyardCard";
        var sfg = zr.GetProperty("selfFromGraveyard");
        if (kind == Str(sfg, "kind") && Canon(t) == Canon(sfg.GetProperty("target"))) return "self";
        if (kind == "spell" && ZrWord(t, zr) is string w && (w == ZrAfterWord(zr) || w == ZrMovedWord(zr))) return "word";
        if (Prop(zr, "diedCard", out var dc) && InVersion(dc) && kind == Str(dc, "kind") && Canon(t) == Canon(dc.GetProperty("target"))) return "diedCard"; // E8a row 4
        if (Prop(zr, "diedCardToBattlefield", out var db) && InVersion(db) && kind == Str(db, "kind") && ZrDiedCardToBattlefield(t, db)) return "diedCardToBattlefield"; // E9b row 10
        if (Prop(zr, "exileHost", out var eh) && InVersion(eh) && kind == Str(eh, "kind") && Canon(t) == Canon(eh.GetProperty("effect").GetProperty("target"))) return "exileHost"; // E9b row 11
        var eu = zr.GetProperty("exileUntil");
        if (kind == Str(eu, "kind") && Prop(effect, "until", out _) && ZrOfModeFields(t, eu.GetProperty("target"))) return "exileUntil";
        return null;
    }
    private static bool ZrDiedCardToBattlefield(JsonElement t, JsonElement db)
    {
        string also = Str(db, "targetAlso")!; var want = db.GetProperty("target");
        return Prop(t, also, out var st) && st.ValueKind == JsonValueKind.Array && st.GetArrayLength() > 0 && st.EnumerateArray().All(x => x.ValueKind == JsonValueKind.String && x.GetString() != "")
            && t.EnumerateObject().Count() == want.EnumerateObject().Count() + 1 && want.EnumerateObject().All(p => Prop(t, p.Name, out var v) && Canon(v) == Canon(p.Value));
    }
    /// <summary>A moveZone that is a zone return: true (implemented), false (a zone-return target with a fault: Unimplemented), null (not one).</summary>
    private bool? ZrShape(JsonElement e, string kind, bool isList, JsonElement owner, JsonElement list, JsonElement zr)
    {
        if (!Prop(e, "target", out var t) || ZrTargetKind(t, kind, e, zr) is not string tk) return null;
        string? dest = Str(e, "destination"), under = Str(e, "under"), until = Str(e, "until"), delay = Str(e, "delayUntil");
        bool flags = Prop(e, "optional", out _) || Prop(e, "ifYouDid", out _) || Prop(e, "ifYouDidNot", out _);
        bool No() { Bad("Unimplemented"); return false; }
        string w = tk == "word" ? ZrWord(t, zr)! : tk;
        if (w == "graveyardCard")
        {
            var gc = zr.GetProperty("graveyardCard");
            if (!Prop(gc.GetProperty("nodes").GetProperty("moveZone"), kind, out var gd) || dest == null || !Has(gd, dest)) return No();
            if (until != null || delay != null || under != null || flags) return No();
            if (kind == "activated" && Str(owner, "zone") == Str(gc, "notFromZone")) return No();
            return true;
        }
        if (w == "self")
        {
            var sfg = zr.GetProperty("selfFromGraveyard");
            if (Str(owner, "zone") != Str(sfg, "zone") || dest == null || !Has(sfg.GetProperty("destinations"), dest)) return No();
            if (until != null || delay != null || under != null || flags) return No();
            return true;
        }
        if (w == "exileHost")
        {
            var eh = zr.GetProperty("exileHost");
            return !isList && Prop(owner, "trigger", out var ht) && Canon(ht) == Canon(eh.GetProperty("trigger")) && Canon(e) == Canon(eh.GetProperty("effect")) || No();
        }
        if (w == "diedCardToBattlefield")
        {
            var db = zr.GetProperty("diedCardToBattlefield"); var like = zr.GetProperty("diedCard");
            return !isList && Prop(owner, "trigger", out var tr) && Str(tr, "on") == Str(like, "event") && !Prop(tr, "orOn", out _) && !Prop(tr, "oneOrMore", out _)
                && Prop(tr, "source", out var ts) && Str(ts, "of") == Str(like, "sourceOf") && dest == Str(db, "destination") && under == Str(db, "under")
                && e.EnumerateObject().All(x => x.Name is "node" or "destination" or "target" or "under") || No();
        }
        if (w == "diedCard")
        {
            var dc = zr.GetProperty("diedCard");
            return !isList && Prop(owner, "trigger", out var tr) && Str(tr, "on") == Str(dc, "event") && !Prop(tr, "orOn", out _) && !Prop(tr, "oneOrMore", out _)
                && Prop(tr, "source", out var ts) && Str(ts, "of") == Str(dc, "sourceOf") && dest != null && Has(dc.GetProperty("destinations"), dest)
                && e.EnumerateObject().All(x => x.Name is "node" or "destination" or "target") || No();
        }
        if (w == "exileUntil")
        {
            var eu = zr.GetProperty("exileUntil");
            if (kind != Str(eu, "kind") || dest != Str(eu, "destination") || until == null || !Has(eu.GetProperty("until"), until)) return No();
            if (delay != null || under != null || flags) return No();
            return true;
        }
        var rm = zr.GetProperty("returnMoved");
        if (kind != "spell" || !isList || list.GetArrayLength() < 2) return No(); // a mode is a list of one effect too
        var first = list[0]; var second = list[1];
        bool firstOk = Str(first, "node") == "moveZone" && Prop(first, "target", out var ft) && ZrWord(ft, zr) == ZrAfterWord(zr) && Str(first, "destination") == Str(rm, "afterDestination");
        bool secondOk = Str(second, "node") == "moveZone" && Prop(second, "target", out var st2) && ZrWord(st2, zr) == ZrMovedWord(zr);
        if (!firstOk || !secondOk || Str(owner, "targets") != ZrAfterWord(zr) || flags) return No();
        if (w == ZrAfterWord(zr))
        {
            if (under != null || until != null || delay != null) return No();
            if (Prop(t, "quantity", out var q) && !ZrAnyNumber(q, zr)) return No();
            return true;
        }
        if (dest != Str(rm, "destination") || under == null || until != null) return No();
        return true;
    }
    /// <summary>An activated ability: a sacrifice-a-[selector] cost not with a mana effect (sacrificeChosen.notWithEffects); with `zone`
    /// graveyard, exactly selfFromGraveyard.effects effect(s), the moveZone of the self target, and none of the costs listed.</summary>
    private void ZrActivated(JsonElement a)
    {
        // D109 (manifest exileSelfCost): the cost "exile this": not with these fields or effects
        if (V.TryGetProperty("exileSelfCost", out var xc) && InVersion(xc) && Prop(a, "costs", out var xcs) && xcs.ValueKind == JsonValueKind.Array && xcs.EnumerateArray().Any(c => Str(c, "cost") == Str(xc, "cost"))
            && (xc.GetProperty("notWithFields").EnumerateArray().Any(f => Prop(a, f.GetString()!, out _))
                || Prop(a, "effects", out var xes) && xes.ValueKind == JsonValueKind.Array && xes.EnumerateArray().Any(e => Str(e, "node") is string xn && Has(xc.GetProperty("notWithEffects"), xn)))) Bad("Unimplemented");
        if (!ZrOn(out var zr)) return;
        var costs = Prop(a, "costs", out var cs) && cs.ValueKind == JsonValueKind.Array ? cs.EnumerateArray().Where(c => c.ValueKind == JsonValueKind.Object).ToList() : new();
        var effs = Prop(a, "effects", out var es) && es.ValueKind == JsonValueKind.Array ? es.EnumerateArray().ToList() : new();
        var sc = zr.GetProperty("sacrificeChosen");
        if (costs.Any(c => Str(c, "cost") == "sacrifice" && Prop(c, "selector", out var sl) && ZrSacrificeChosen(sl, zr))
            && effs.Any(e => Str(e, "node") is string n && Has(sc.GetProperty("notWithEffects"), n))) Bad("Unimplemented");
        if (Prop(sc, "countOnlyCost", out _) && costs.Any(c => Str(c, "cost") == "sacrifice" && Prop(c, "count", out var ct) // E8a row 5
                && (!(Prop(c, "selector", out var csl) && ZrSacrificeChosen(csl, zr)) || (ct.TryGetInt32(out int ctn) && ctn > 1 && costs.Count > 1)))) Bad("Unimplemented");
        var sfg = zr.GetProperty("selfFromGraveyard");
        if (Str(a, "zone") != Str(sfg, "zone")) return;
        bool SelfSel(JsonElement c) => Prop(c, "selector", out var sl) && Canon(sl) == "{\"self\":true}";
        if (effs.Count != sfg.GetProperty("effects").GetInt32() || Str(effs[0], "node") != Str(sfg, "node") || !Prop(effs[0], "target", out var t) || Canon(t) != Canon(sfg.GetProperty("target"))
            || costs.Any(c => Str(c, "cost") is string cn && (Has(sfg.GetProperty("costsNot"), cn) || (Has(sfg.GetProperty("selfCostsNot"), cn) && SelfSel(c))))) Bad("Unimplemented");
    }

    // ---------------------------------------------------------------- constraint grammar (data)
    private void Constraints(string scope, JsonElement obj)
    {
        foreach (var c in V.GetProperty("constraints").EnumerateArray())
        {
            if (Str(c, "scope") != scope) continue;
            bool all = c.GetProperty("if").EnumerateArray().All(m => Holds(m, obj));
            bool violated = Str(c, "kind") == "forbids" ? all : all && !c.GetProperty("then").EnumerateArray().All(m => Holds(m, obj));
            // 0.3.42 (v0.28): `except` lifts the constraint from `exceptSince` on when all its matchers hold.
            if (violated && Prop(c, "exceptSince", out var es) && int.Parse(es.GetString()!.Split('.')[1]) <= minor
                && c.GetProperty("except").EnumerateArray().All(m => Holds(m, obj))) violated = false;
            if (violated) Bad("Constraint");
        }
    }

    private static bool Holds(JsonElement m, JsonElement root)
    {
        var vals = Walk(root, Str(m, "path")!);
        Prop(m, "value", out var want);
        switch (Str(m, "op"))
        {
            case "present": return vals.Count > 0;
            case "absent": return vals.Count == 0;
            case "eq": return vals.Any(x => Same(x, want));
            case "ne": return vals.Any(x => !Same(x, want));
            case "in": return vals.Any(x => want.EnumerateArray().Any(y => Same(x, y)));
            default: throw new InvalidOperationException("unknown op");
        }
    }

    private static bool Same(JsonElement a, JsonElement b) => a.ValueKind == b.ValueKind && (a.ValueKind is JsonValueKind.True or JsonValueKind.False || Canon(a) == Canon(b));

    private static List<JsonElement> Walk(JsonElement root, string path)
    {
        var cur = new List<JsonElement> { root };
        foreach (var seg in path.Split('.'))
        {
            string name = seg, idx = "";
            int br = seg.IndexOf('[');
            if (br >= 0) { name = seg.Substring(0, br); idx = seg.Substring(br + 1, seg.Length - br - 2); }
            var next = new List<JsonElement>();
            foreach (var e in cur)
            {
                if (!Prop(e, name, out var ch) || ch.ValueKind == JsonValueKind.Null) continue;
                if (br < 0) next.Add(ch);
                else if (ch.ValueKind == JsonValueKind.Array)
                {
                    if (idx == "*") next.AddRange(ch.EnumerateArray());
                    else if (int.TryParse(idx, out int i) && i < ch.GetArrayLength()) next.Add(ch[i]);
                }
            }
            cur = next;
        }
        return cur;
    }
}
