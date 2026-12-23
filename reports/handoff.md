# Handoff note

This file is written by `glasscolumn run`, so its numbers always match the data.

## Brief

A distillation column drifts slowly all day, so fixed high and low limits either miss faults or ring all the time.
The question was: can the sensors alone show that something has just changed, and suggest where to look first?

## Data

- 119 runs of a real laboratory batch column, 38 normal and 81 with faults, 693,790 seconds in all.
- Faults were marked by the people who ran the column. Those marks are expert judgement, not exact times.

## Method

1. Average each sensor over ten seconds. Compare the last minute or less with the time before it.
2. Divide each change by the size it normally stays under. That size is learnt from normal runs only.
3. Sound an alarm when two signs are too large for 30 seconds.
4. Suggest causes from the most similar known faults.

Heater, pump and valve settings are not used, because reading them would give the answer away.
Every score comes from operating points the detector had not seen.

## Shown on this data

| | This detector | Fixed limits |
|---|---|---|
| Faults caught, of 157 | 82 | 47 |
| Expected by luck alone | 15 | 21 |
| False alarms an hour | 0.56 | 0.83 |
| Median seconds to alarm | 50 | 70 |

- With the operating points grouped in 5 other ways, it caught between 67 and 86. Quote the range, not one number.
- It caught at least one fault in 56 of the 79 runs with a marked fault.
- The first cause it named was right for 51 of 95 faults with a known cause. Always naming the commonest cause would be right 35 times.
- The right cause was in its top three 69 times, against 56 for always naming the three commonest.

| Cause | Faults | Caught | Median seconds to alarm |
|---|---|---|---|
| Sensor giving false readings | 8 | 7 | 20 |
| Foam in the column | 2 | 2 | 50 |
| Gas leaking in | 13 | 3 | 40 |
| Condenser cooling changed | 7 | 4 | 55 |
| Vacuum pressure changed | 6 | 6 | 25 |
| Boiler running dry | 2 | 1 | 350 |
| Reflux changed | 7 | 5 | 70 |
| Less heat to the boiler | 35 | 25 | 60 |
| More heat to the boiler | 8 | 6 | 45 |
| Liquid drawn off | 7 | 0 |  |
| Cause not recorded | 62 | 23 | 60 |

## Not shown

- Nothing here was tested on a full-size plant. This column is 30 mm wide.
- No saving in money, energy or product was measured, so none is claimed.
- Several causes have fewer than ten examples. Treat their rows as hints.
- Causes were named from the moment the experts marked, not from the alarm.

## Limits to know about

- It misses more than half of these: gas leaking in, liquid drawn off.
- A very slow change is taken as normal, because the "before" window drifts with it.
- An alarm that was already on when a fault began is counted as a miss.
- Right after a fault the column is still settling. Alarms then are 0.25 an hour, and are counted apart.

## Next steps

1. Run it beside the operators on one column for a few weeks without acting on it, and log every alarm.
2. Add the heater and pump settings, so a planned change does not look like a fault.
3. Collect more examples of the causes it misses before trusting it with them.

## How to run it again

`glasscolumn run` rebuilds everything. `glasscolumn check FILE.csv` checks one new sensor file.
Settings are in `config.yml`, and each one has a comment.
