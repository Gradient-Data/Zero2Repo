# Independent time-zone oracle

F02_zoneinfo_2026e.zip contains TZif data compiled from IANA release 2026e, not from VelnDB tables or output. Source: https://data.iana.org/time-zones/releases/tzdata2026e.tar.gz

Source archive SHA-256: b26882805f26aac59d5b222978e6580484b834ccdc98be89df2f05a6dc53a652

Compiled with the system zic using -b fat over africa, antarctica, asia, australasia, europe, northamerica, southamerica, etcetera and backward. Fat format avoids the older zic slim-format issue described in the upstream 2026b NEWS. The archive includes the upstream release version and license. Tests read the files through Python ZoneInfo.from_file and need neither installed zone data nor a network.

The existing named-zone test keeps winter/summer historical coverage and adds uniquely mapped dates that distinguish the 2026b Canadian, 2026c Alberta/Morocco, 2026d Northwest Territories, and 2026e Manitoba/Ireland changes documented in upstream NEWS. It remains one collected test: the added observations close its exact-release gap without a parameter matrix.
