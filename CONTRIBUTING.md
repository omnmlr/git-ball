# Contributing to GitBall

Start with the offline quickstart. Reproduce changes using small synthetic fixtures and add focused regression tests. Source additions should document coverage, update cadence, license, redistribution terms and how data can be verified. Never commit credentials, phone numbers, screenshots of private conversations or raw chat logs. Before connecting bots to any actual group, get permission from its administrators.

Run `python3 -m unittest discover -s tests -v` and `(cd analytics && python3 -m unittest -v)`. The separate analytics README shows how to fetch pinned source data and reproduce the historical experiment.
