# Camera inspection system

Synthetic reference written for this project. The accuracy figures come from the detector in the edge-defect-inspect project.

## What it does

Each line has one camera station. A detection model looks at every image and reports the defect type and a box around each defect. Each report becomes one row in the defect log, with the time, line, coil, defect type and severity.

## Confidence threshold

The station reports a defect only when the model's confidence is 0.25 or higher. Lowering the threshold finds more defects and raises false alarms.

## Known weaknesses

The model is weakest on crazing and rolled-in scale, because both are faint and low in contrast. Its detection score (mAP50) is about 0.39 for crazing and 0.57 for rolled-in scale, against 0.93 for patches and scratches. Defects of these two types need manual verification by an operator.

## What the defect log holds

The defect log has one row per defect: an id, the time, the line (L1, L2 or L3), the coil id, the defect type and the severity (minor, major or critical). The log covers 1 November 2026 to 14 December 2026.
