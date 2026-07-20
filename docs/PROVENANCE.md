# Clean-room provenance

This repository is independently implemented from a blank directory. Its only
dataset is produced by the deterministic generator in this repository. The
generator uses fictional entities, products, cost centers, journal events,
budgets, and exchange rates. The rates are synthetic mathematical values and
are not market observations.

The runtime accepts no external data path, URL, credential, account, or API.
Financial rules are limited to generic double-entry bookkeeping, functional-
currency journals, translation into a USD management-reporting currency, a
management P&L, and budget variance. It does not implement or claim statutory
reporting, transaction-currency accounting, realized FX, tax, consolidation,
cash-flow reporting, or employer-specific business rules.

Translated journal-line amounts use a documented fixed scale of eight decimal
places before aggregation. Tests independently reproduce that conversion from
the generated CSV rows without calling production reporting helpers.

Every generated release artifact displays `SYNTHETIC DATA`, the seed, and the
fixed data horizon. Automated checks reduce leakage risk; a human clean-room
review remains a release requirement because non-reuse cannot be proven solely
by software.
