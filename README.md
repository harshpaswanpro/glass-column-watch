# Glass Column Watch

> **Can sensors catch a distillation fault early?** The detector catches 82 of 157 faults on a real glass column. Fixed limits catch 47.

Spots faults on a real distillation column from its sensors, and suggests what went wrong.

**[Take the night shift](https://harshpaswanpro.github.io/glass-column-watch/)**: stand beside the glowing column, ride up inside it with the vapour, and try to beat the detector.

![A tour of the page](assets/tour.gif)

## The problem

A distillation column splits a liquid mixture by boiling it. In a batch column the readings drift all day as the light liquid boils away.
Fixed high and low limits cannot tell that drift from a fault, so they miss faults or ring for nothing.

This project looks for sudden change instead. It was tested on 119 runs of a real laboratory column, 693,790 seconds of sensor data in all.

## What it found

| | This detector | Fixed limits |
|---|---|---|
| Faults caught, of 157 | 82 | 47 |
| Expected by luck alone | 15 | 21 |
| False alarms an hour | 0.56 | 0.83 |
| Typical wait before the alarm | 50 s | 70 s |

- Every score comes from operating points the detector had not learnt from.
- The count depends on how the runs are split. Over six different splits it caught between 67 and 86.
- The real cause was its first guess for 51 of 95 faults, and in its top three for 69. Always naming the commonest causes would score 35 and 56.

![Which faults it catches](assets/by_cause.png)

![Stricter limits ring less but miss more](assets/limits.png)

## What it does not show

- It was not tested on a full-size plant. This column is 30 mm wide.
- No saving in money, energy or product was measured, so none is claimed.
- It never caught liquid being drawn off, and missed 10 of 13 gas leaks.
- Several causes have fewer than ten examples.

## How it works

1. **Prepare.** SQL averages each sensor over ten seconds and checks for gaps, repeats and missing labels.
2. **Measure change.** Each sensor's last minute or less is compared with the time before it. Only past readings are used.
3. **Compare with normal.** Each change is divided by the size it normally stays under, learnt from normal runs only.
4. **Sound the alarm.** Two signs must be too large for 30 seconds.
5. **Suggest a cause.** The five most similar known faults vote.

Heater, pump and valve settings are left out on purpose, because reading them would give the answer away.

I also tried letting the data choose how many signs must agree. It caught five more faults, but false alarms rose from 0.56 to 0.90 an hour, so I kept two.

## Run it

```
pip install -e ".[dev]"
glasscolumn run                           # test the detector, write reports, charts and page
glasscolumn check data/sample_run.csv     # look for faults in one new sensor file
pytest
```

The sample file prints:

```
1 alarm
11:30:50 to 11:35:50  signs: PY23, PDI701, PY23 noise  look first at: Vacuum pressure changed; Reflux changed; More heat to the boiler
```

With Docker: `docker build -t glasscolumn . && docker run --rm glasscolumn`

## What is here

| Path | What it is |
|---|---|
| `reports/handoff.md` | Brief, method, results, limits and next steps for whoever takes this over |
| `reports/fault_log.xlsx` | Every fault with its cause and result. Totals are formulas |
| `docs/index.html` | The page, one file with no outside libraries |
| `src/glasscolumn/` | `source` reads the data, `detector` finds change, `study` tests it, `site` builds the page |
| `config.yml` | Every setting, each with a comment |
| `tests/` | 32 tests, run on every push |

## Data

[Batch Distillation Data for Developing Machine Learning Anomaly Detection Methods](https://zenodo.org/records/25055495), RPTU Kaiserslautern-Landau, CC BY 4.0. See [data/README.md](data/README.md) for what was changed.

The code is under the MIT licence.

**[See all my projects](https://harshpaswanpro.github.io/)** in one room.
