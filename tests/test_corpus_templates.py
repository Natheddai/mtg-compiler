"""The sentence template the corpus line groups residue by, and the basic-land test."""
from mtg_compiler.corpus import is_basic, template_of


def test_template_normalisation():
    assert template_of("Dáin, Lord of the Iron Hills deals 3 damage.", "Dáin, Lord of the Iron Hills") == "CARDNAME deals N damage"
    assert template_of("Dáin deals 3 damage.", "Dáin, Lord of the Iron Hills") == "CARDNAME deals N damage"
    assert template_of("~ gets +2/+2.", "Foo") == "CARDNAME gets +N/+N"
    assert template_of("{2}{R}, {T}: Add {G}. (Reminder text.)", "Foo") == "{M}{M}, {T}: add {M}"
    assert template_of("Flying, haste", "Foo") == "flying, haste"
    assert template_of("Equip {X}", "Foo") == "equip {X}"


def test_basic_land_names():
    assert is_basic("Plains") and is_basic("Snow-Covered Island") and not is_basic("Plateau")
