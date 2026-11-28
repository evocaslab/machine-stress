# Brand book: machine-stress

Name: `machine-stress`. Tagline: "Load it, measure it, stop in time." The name, colours, fonts and marks are one source,
[brand/brand.yaml](../brand/brand.yaml), with the master SVGs in [brand/masters/](../brand/masters/); this page is the
prose around them. The command is `machine-stress`; the Python distribution is `evocaslab-machine-stress` (not published yet).

## Mission

Put a CPU or GPU under full load and record its power and temperature, with limits that stop the run.

## Vision

Knowing what a machine draws and how hot it gets under load is one safe command, with readings other tools can trust.

## Audience

People who run their own Linux machines and want to know the power draw, the temperatures and the throttling under a full CPU or GPU load. Second: tools and AI agents that read the versioned JSON-lines output.

## Values

1. **Safety before load.** No run starts at or above a temperature limit, and an unreadable sensor is a refusal.
2. **Unknown is not zero.** A sensor that cannot be read says why; it is never written as a measurement.
3. **Local only.** Nothing is sent anywhere, and the tool never runs `sudo`.

## Voice

Plain and exact: say what the tool does to which file, with the command that shows it. No marketing words.

| Do | Do not |
| --- | --- |
| Write "refused: CPU 91 C >= limit 90 C" | Write "pushes your rig to the max" |
| Keep the name in code type: `machine-stress` | Capitalise it, translate it or add a logo-style suffix |

## Logo rules

The mark is a rising load curve under a limit line in the ink colour, with one dot in the accent colour. Use it as supplied, on the paper
colour or a calm background; keep a quarter of its width free on every side; 16 px is the smallest size (use the small
mark there). Do not stretch, rotate, recolour or add effects. The artwork is CC-BY-4.0; a fork uses its own name and
mark.
