# Overrides: hand-corrected DSL files keyed by oracle ID

A file named `<oracleId>.json` (full card DSL plus an `_overrideReason` string)
marks that card as hand-owned: the intake gives any translation of it the status
`overridden`, and `intake-queue` leaves it out.

The compile pipeline (`tools/deck_report.py::compile_card`) does not read this
directory, so an override changes no report. There are no override files.
