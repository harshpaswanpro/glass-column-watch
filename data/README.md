# Data

All readings come from this published dataset, version 1.1.4, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/):

> Batch Distillation Data for Developing Machine Learning Anomaly Detection Methods.
> RPTU Kaiserslautern-Landau, Laboratory of Engineering Thermodynamics. https://zenodo.org/records/25055495

| File | What it holds |
|---|---|
| `readings.parquet` | Every run, averaged to ten seconds. `T703_moved` is how much `T703` moved inside the ten seconds |
| `runs.csv` | One row per run: mixture, operating point, normal or fault, length |
| `incidents.csv` | What the experimenters wrote about each incident, one row per start time |
| `sample_run.csv` | 22 minutes of one run at one second, to try `glasscolumn check` |

Changes made: only the running phase is kept, readings are averaged and rounded, and each incident is given a cause group.

Labels in `readings.parquet`: 0 normal, 1 fault present but not yet visible, 2 fault visible, 3 recovering.

One label was corrected. A heater increase to 297.5 W was marked as reduced heat, but the heater's own record shows it going up from 210 W.
It is counted as more heat here.

To rebuild these files, download archives 00 and 01 from the link above and run `glasscolumn prepare FOLDER`.
