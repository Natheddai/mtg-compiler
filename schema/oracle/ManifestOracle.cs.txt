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
    private bool InVersion(JsonElement spec) => !Prop(spec, "since", out var sv) || int.Parse(sv.GetString()!.Split('.')[1]) <= minor;

    public Result Check(string cardJson, string version = "0.6")
    {
        var o = new ManifestOracle(this) { minor = int.Parse(version.Split('.')[1]) };
        o.BuildWords();
        using var d = JsonDocument.Parse(cardJson);
        if (!o.Dfc(d.RootElement)) o.Card(d.RootElement);
        if (o.bad.Count == 0) return new Result(true, null, o.bad);
        string top = o.bad.OrderBy(c => Array.IndexOf(Ranks, c)).First();
        return new Result(false, top, o.bad);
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
        foreach (var key in new[] { "eachTarget", "randomTarget" })
        {
            if (!V.TryGetProperty(key, out var sp) || !InVersion(sp) || Str(owner, "node") is not string node) continue;
            if (!Prop(sp.GetProperty("nodes"), node, out var kinds) || !Has(kinds, kind)) continue;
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

    private void ChosenEntry(JsonElement e, string field, string position)
    {
        if (!V.GetProperty("selector").TryGetProperty("chosen", out var ch) || !InVersion(ch)) { Bad("Vocabulary"); return; }
        if (e.EnumerateObject().Count() != 1 || Str(e, "chosen") is not string kind) { Bad("Structure"); return; }
        if (!Prop(ch.GetProperty("fields"), field, out var want) || want.GetString() != kind) { Bad("Parameter"); return; }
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
        foreach (var face in new[] { front, back }) { using var fd = JsonDocument.Parse(face.ToJsonString()); Card(fd.RootElement.Clone()); }
        return true;
    }

    // ---------------------------------------------------------------- card
    private void Card(JsonElement c)
    {
        if (c.ValueKind != JsonValueKind.Object) { Bad("Structure"); return; }
        var cardTypes = M.GetProperty("cardTypes");
        var types = Strings(c, "types", true);
        if (types != null)
        {
            if (types.Count == 0) Bad("Structure");
            foreach (var t in types) if (!Has(cardTypes, t)) Bad("Vocabulary");
            if (types.Count > 0 && types.All(t => Has(cardTypes, t)))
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
            foreach (var s in Strings(c, "subtypes", false) ?? new()) if (Has(V.GetProperty("unimplementedSubtypes"), NormSub(s))) Bad("Unimplemented"); // 0.3.6 fix (ruling 4ff86d6): the key is under v06
        foreach (var s in Strings(c, "supertypes", false) ?? new()) if (!Has(M.GetProperty("supertypes"), s)) Bad("Vocabulary");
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
            else if (V.TryGetProperty("dfc", out var dfcSpec0) && Str(dfcSpec0, "layout") == lay.GetString() && !InVersion(dfcSpec0))
                Bad("Unimplemented"); // 0.3.38: the dfc layout from the dfc spec's `since`
        }
        foreach (var p in c.EnumerateObject())
            if (!Has(V.GetProperty("cardFields"), p.Name)
                || (V.TryGetProperty("cardFieldsSince", out var cfs) && cfs.TryGetProperty(p.Name, out var fsince) && int.Parse(fsince.GetString()!.Split('.')[1]) > minor))
                Bad("Structure"); // unknown card key (0.3.13: or one from a later schema MINOR)
        foreach (var k in M.GetProperty("unsupportedCardKeys").EnumerateArray()) if (Prop(c, k.GetString()!, out _)) Bad("Unimplemented");
        ManaCostSymbols(c);
        // 0.3.21: the card's self cost modifier (manifest `v06.selfCostModifier`), from its `since`.
        if (V.TryGetProperty("selfCostModifier", out var scs) && InVersion(scs) && Prop(c, "costModifier", out var scm))
        {
            if (scm.ValueKind != JsonValueKind.Object) Bad("Structure");
            else { Fields(scm, scs.GetProperty("fields"), "costModifier", null, scm, null); CostModifierRules(scm); }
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
        if (Prop(c, "spell", out var sp)) { if (sp.ValueKind != JsonValueKind.Object) Bad("Structure"); else Body(sp, "spell"); }
        Adventure(c, types ?? new());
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
        if (Flag(spec, "passthrough")) { Prevention(a); EntryRules(a); return; }
        Body(a, kind);
        if (kind == "triggered") Delayed(a);
        if (kind == "keyword" && depth == 0) Expand(a);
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
        if (scope == "other" && Prop(er, "otherScopeNodes", out var osn) && !Has(osn, node)) Bad("Unimplemented");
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
    }

    /// <summary>0.3.21 (manifest `v06.costModifier.reductionGenericOnly`): a reduction whose mana amount has a coloured or colorless
    /// symbol is Unimplemented. Only for a well-formed amount (the pattern `v06.manaPattern`).</summary>
    private void CostModifierRules(JsonElement a)
    {
        if (!V.TryGetProperty("costModifier", out var spec)) return;
        // 0.3.22 (manifest `countFields`, `countOf`): a counted amount is {mana, per} or {totalManaValue} (else Parameter); its
        // selector's `of` must be `countOf` and its fields among `countFields` (other known selector fields Unimplemented).
        if (Prop(a, "amount", out var amt) && amt.ValueKind == JsonValueKind.Object && Prop(spec, "countFields", out var cf))
        {
            bool per = Prop(amt, "per", out var pe), tmv = Prop(amt, "totalManaValue", out var te);
            if (tmv && (per || Prop(amt, "mana", out _))) Bad("Parameter");
            var known = V.GetProperty("selector").GetProperty("fields");
            foreach (var (on, sel) in new[] { (per, pe), (tmv, te) })
            {
                if (!on || sel.ValueKind != JsonValueKind.Object) continue;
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
        foreach (var sym in syms.EnumerateArray()) if (mc.Contains("{" + sym.GetString() + "}", StringComparison.Ordinal)) Bad("Unimplemented");
        if (PhyrexianOk(mc, "manaCost")) return;
        NameSymbols(mc);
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
    private bool NameSymbols(string text)
    {
        if (!V.TryGetProperty("manaSymbolUnknown", out var cause)) return false;
        var known = V.TryGetProperty("manaCostUnimplementedSymbols", out var us) ? us.EnumerateArray().Select(x => x.GetString()!).ToHashSet() : new HashSet<string>();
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
        // 0.3.45 (manifest v06.staticAmountNodes): an amount object in power/toughness only on these nodes.
        if (V.TryGetProperty("staticAmountNodes", out var san) && !Has(san.GetProperty("nodes"), node))
            foreach (var pf in new[] { "power", "toughness" }) if (Prop(a, pf, out var pv) && pv.ValueKind == JsonValueKind.Object) Bad("Unimplemented");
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

    private void Expand(JsonElement kw)
    {
        var k = Str(kw, "keyword");
        if (k == null || !V.GetProperty("keywordExpansions").TryGetProperty(k, out var t)) return;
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
            if (!obj.TryGetProperty(s.Name, out var v))
            {
                // 0.3.11 (schema 0.12): "requiredUnless": a required field is excused when the named sibling is present (and in version).
                // 0.3.38: the value may list several siblings with '|' (addMana color: couldProduce|combinations).
                bool excused = Prop(s.Value, "requiredUnless", out var ru) && ru.GetString()!.Split('|')
                    .Any(u => obj.TryGetProperty(u, out _) && specs.TryGetProperty(u, out var us) && InVersion(us));
                if (Flag(s.Value, "required") && !excused) Bad("Structure");
                continue;
            }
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
                if (!ValueSet(spec)!.Contains(v.GetString()!)
                    || (Prop(spec, "valuesSince", out var vsn) && vsn.TryGetProperty(v.GetString()!, out var vsv) && int.Parse(vsv.GetString()!.Split('.')[1]) > minor))
                    Bad("Vocabulary"); // 0.3.14: valuesSince gates a value to a later schema MINOR
                else if (impl.ValueKind == JsonValueKind.Array && !Has(impl, v.GetString()!)
                         && !(Prop(spec, "implementedSince", out var isn) && Prop(isn, v.GetString()!, out var isv) && int.Parse(isv.GetString()!.Split('.')[1]) <= minor)) Bad("Unimplemented"); // 0.3.46
                break;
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
                else if (name == "cost" && Str(owner, "static") == "attackCost" && PhyrexianOk(v.GetString()!, "attackCost.cost")) { }
                else if (!System.Text.RegularExpressions.Regex.IsMatch(v.GetString()!, V.GetProperty("manaPattern").GetString()!) && !NameSymbols(v.GetString()!)
                    && !(HybridInVersion() && System.Text.RegularExpressions.Regex.IsMatch(v.GetString()!, V.GetProperty("manaPatternHybrid").GetProperty("pattern").GetString()!))) Bad("Parameter");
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
                        else if (impl.ValueKind == JsonValueKind.Array && !Has(impl, e.GetString()!)) Bad("Unimplemented");
                    }
                    if (all && Flag(spec, "nonEmpty") && len == 0) Bad("Parameter");
                    if (all && Prop(spec, "implLen", out var il) && len > 0 && len != il.GetInt32()) Bad("Unimplemented");
                    break;
                }
            case "object":
                if (v.ValueKind != JsonValueKind.Object) { Bad("Structure"); break; }
                if (Prop(spec, "fields", out var nested)) Fields(v, nested, kind, condPos, v, null);
                break;
            case "selector":
                {
                    string pos = Str(spec, "position")!;
                    var w = Selector(v, pos, out bool ok);
                    // 0.3.21: a selector slot whose `implemented` list is empty is defined but not implemented (cost modifier amounts, part 2).
                    if (ok && spec.TryGetProperty("implemented", out var simp) && simp.ValueKind == JsonValueKind.Array && simp.GetArrayLength() == 0) { Bad("Unimplemented"); break; }
                    // E1: v06.watcherSource: at triggerSource, a selector with of "permanent" and only the listed fields needs no word.
                    var wsrc = V.GetProperty("watcherSource");
                    bool watcher = pos == "triggerSource" && Prop(v, "of", out var wof) && wof.ValueKind == JsonValueKind.String
                        && wof.GetString() == wsrc.GetProperty("of").GetString()
                        && v.EnumerateObject().All(x => Has(wsrc.GetProperty("fields"), x.Name)
                            || (Prop(wsrc, "fieldsSince", out var wfs) && Prop(wfs, x.Name, out var wfv) && int.Parse(wfv.GetString()!.Split('.')[1]) <= minor)); // 0.3.37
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
                    if (ok && alsoTarget) break;
                    // 0.3.37 (manifest v06.triggerGroups, B1): a triggered effect's group target needs no word (of, mode, fields, nodes' MINOR).
                    if (ok && pos == "target" && kind == "triggered" && GroupTarget(v, owner)) break;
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
                    // 0.3.45 (manifest v06.filteredAffected): a modifyPT / grantKeyword / grantAbility static's group "other Samurai creatures
                    // you control": of and mode as given, only `fields`, at least one of `requiredOneOf` non-empty; no word.
                    if (ok && w == null && pos == "staticAffected" && V.TryGetProperty("filteredAffected", out var fa) && InVersion(fa) && Str(owner, "static") is string fst
                        && Has(fa.GetProperty("nodes"), fst) && Str(v, "of") == Str(fa, "of") && Str(v, "mode") == Str(fa, "mode")
                        && v.EnumerateObject().All(x => Has(fa.GetProperty("fields"), x.Name))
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
            case "effects": Effects(v, kind, owner); break;
            case "abilities": // 0.3.27 (manifest type "abilities"): a token's own abilities, judged as a card's
                if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                { var keep = lastWord; foreach (var ab in v.EnumerateArray()) Ability(ab, 0); lastWord = keep; }
                break;
            case "ability": // 0.3.37 (C1; manifest field type "ability", 0.3.36 grantAbility): a granted ability, activated or triggered, judged as a card's
                if (v.ValueKind != JsonValueKind.Object) { Bad("Structure"); break; }
                // 0.3.42 (manifest v06.grantedKeywordAbility): from `since`, a keyword ability in `keywords` (its expansion is granted).
                bool gkw = Str(v, "kind") == "keyword" && V.TryGetProperty("grantedKeywordAbility", out var gka) && InVersion(gka)
                           && gka.TryGetProperty("keywords", out var gkl) && gkl.EnumerateArray().Any(x => x.GetString() == Str(v, "keyword"));
                if (!gkw && Str(v, "kind") is not ("activated" or "triggered")) { Bad("Unimplemented"); break; }
                // 0.3.42 (manifest v06.grantedManaAbility): a granted activated ability whose every effect adds mana (605.1a) from `since`.
                if (Str(v, "kind") == "activated" && Prop(v, "effects", out var gme) && gme.ValueKind == JsonValueKind.Array && gme.GetArrayLength() > 0
                    && gme.EnumerateArray().All(x => Str(x, "node") == "addMana")
                    && !(V.TryGetProperty("grantedManaAbility", out var gma) && InVersion(gma))) { Bad("Unimplemented"); break; }
                { var keep = lastWord; Ability(v, 1); lastWord = keep; }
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
                    break;
                case "enumlist":
                    if (val.ValueKind != JsonValueKind.Array) { Bad("Structure"); break; }
                    if (val.GetArrayLength() == 0) Bad("Parameter");
                    foreach (var e in val.EnumerateArray())
                        if (e.ValueKind == JsonValueKind.Object && Prop(e, "chosen", out _)) ChosenEntry(e, p.Name, position); // 0.3.38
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
        return wordOf.TryGetValue(position, out var m) && m.TryGetValue(Canon(s), out var w) ? w : null;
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
            foreach (var p in sel.EnumerateObject()) if (!Has(cf, p.Name) && known.TryGetProperty(p.Name, out _)) Bad("Unimplemented");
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
            if (!V.GetProperty("costs").GetProperty("kinds").TryGetProperty(cn, out var ck)) { Bad("Vocabulary"); allImpl = false; continue; }
            string cpos = kind == "keyword" ? "activated" : kind;
            if (!Has(ck.GetProperty("positions"), cpos) || (spec.GetProperty("costs").GetArrayLength() > 0 && !Has(spec.GetProperty("costs"), cn))) { Bad("Slot"); allImpl = false; continue; }
            int before = bad.Count;
            Fields(c, ck.GetProperty("params"), "cost", null, c, "cost");
            if (ck.GetProperty("objectScope").GetArrayLength() > 0 && Prop(c, "selector", out var cs) && cs.ValueKind == JsonValueKind.Object && bad.Count == before && Canon(cs) != "{\"self\":true}") Bad("Constraint");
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
        if (cn == "controls" && bad.Count == before)
        {
            bool atLeast = !Prop(v, "atLeast", out var al) || (al.TryGetInt32(out int a1) && a1 == 1) || AtPos("atLeastSince"); // 0.3.37
            bool shape = Prop(v, "selector", out var sel) && sel.ValueKind == JsonValueKind.Object && sel.EnumerateObject().Count() == 2
                && Str(sel, "of") == "permanent" && Str(sel, "definition") != null;
            shape |= sel.ValueKind == JsonValueKind.Object && AtPos("anySelectorSince");
            if (!atLeast || !shape) Bad("Unimplemented");
        }
    }

    // ---------------------------------------------------------------- effects
    private void Effects(JsonElement v, string kind, JsonElement owner)
    {
        if (v.ValueKind != JsonValueKind.Array) { Bad("Structure"); return; }
        var ak = V.GetProperty("abilityKinds").GetProperty(kind);
        int count = v.GetArrayLength();
        if (count == 0) { Bad("Structure"); return; }
        if (AttachThenReflexive(v, kind)) return; // 0.3.42 (manifest v06.attachThenReflexive): Thorin's pair is checked whole
        // 0.3.46 (manifest v06.effectLists): a spell's or triggered ability's list, each effect a listed node.word (checked per effect
        // below, with the spell targets its word needs); the count rules give way to the list's.
        JsonElement el = default, lshapes = default;
        bool isList = V.TryGetProperty("effectLists", out el) && InVersion(el) && Prop(el.GetProperty("shapes"), kind, out lshapes)
            && count == el.GetProperty("maxEffects").GetInt32();
        var listWords = new List<string?>();
        if (isList) { }
        else if (count > ak.GetProperty("maxEffects").GetInt32()) Bad("Constraint");
        else if ((Prop(ak, "implementedEffectsMax", out var emx) ? count > emx.GetInt32() : count != ak.GetProperty("implementedEffects").GetInt32())
                 && !(kind == "triggered" && DeclaredSequence(v))) Bad("Unimplemented"); // 0.3.37: v06.triggerEffectSequences
        int targeted = 0; bool hasTarget = false, sawOptional = false;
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
            int before = bad.Count; lastWord = null;
            Fields(e, en.GetProperty("slots"), kind, null, e, "node");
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
            if (V.TryGetProperty("effectSlotKinds", out var esk) && Prop(esk, node, out var eskn)
                && eskn.EnumerateObject().Any(x => Prop(e, x.Name, out _) && !Has(x.Value, kind))) { Bad("Unimplemented"); continue; }
            // 0.3.27 (manifest abilityKinds.<kind>.effectsImplementedSince): a legal node implemented from a later MINOR is Unimplemented before it.
            if (!Has(ak.GetProperty("effectsImplemented"), node)
                || (Prop(ak, "effectsImplementedSince", out var eis) && Prop(eis, node, out var eisv) && int.Parse(eisv.GetString()!.Split('.')[1]) > minor)) { Bad("Unimplemented"); continue; }
            // 0.3.28 (manifest triggerTarget.implements): in those kinds, the node needs a chosen target (triggerTarget's shape) in the named slot.
            {
                var tt = V.GetProperty("triggerTarget");
                bool alsoOk = tt.TryGetProperty("implementsAlso", out var ia) && Prop(ia, node, out var iaa) && Prop(e, Str(iaa, "slot")!, out var iav)
                    && TriggerTargetShape(iav, tt) && AlsoSlot(e, Str(iaa, "slot")!, tt); // 0.3.35
                if (Has(tt.GetProperty("kinds"), kind) && Prop(tt.GetProperty("implements"), node, out var tslot)
                    && !(Prop(e, tslot.GetString()!, out var tsv) && TriggerTargetShape(tsv, tt)) && !alsoOk) { Bad("Unimplemented"); continue; }
            }
            if (isList) listWords.Add(bad.Count == before ? lastWord : null);
            if (bad.Count != before || lastWord == null) continue;
            string w = lastWord;
            if (w.StartsWith("target", StringComparison.Ordinal) && Prop(ak, "maxTargetedEffects", out var mt) && ++targeted > mt.GetInt32()) Bad("Unimplemented");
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
            || v.EnumerateArray().Zip(listWords).Any(p => !Has(lshapes, Str(p.First, "node") + "." + p.Second))))
        {
            if (count > ak.GetProperty("maxEffects").GetInt32()) Bad("Constraint");
            else if (Prop(ak, "implementedEffectsMax", out var emx2) ? count > emx2.GetInt32() : count != ak.GetProperty("implementedEffects").GetInt32()) Bad("Unimplemented");
        }
        ComputedAmounts(kind, v, hasTarget || (spellTargets != null && spellTargets != "none"));
    }

    /// <summary>0.3.46 (manifest v06.effectLists): a list effect's node.word is listed, and a targeted word needs the spell's
    /// `targets` the manifest names for it (`spellTargets`); an untargeted word needs none.</summary>
    private static bool ListShape(JsonElement el, JsonElement shapes, string node, string w, string? spellTargets)
    {
        string key = node + "." + w;
        if (!Has(shapes, key)) return true; // judged by the count rules after the loop
        if (Prop(el, "spellTargets", out var st) && Prop(st, key, out var need)) return spellTargets == need.GetString();
        return !w.StartsWith("target", StringComparison.Ordinal);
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
