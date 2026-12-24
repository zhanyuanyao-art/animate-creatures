# It fails, or it passes and looks wrong

All motion comes from the numbers in `assets/species/SPECIES.json`. Copy the file, change numbers there, and run `animate`, `check` and `sheet` again. Do not hand-edit keyframes: the next run overwrites them.

How it works: the footfalls are planned first and the feet are nailed to the ground. Then the trunk moves. Then the legs are solved to reach from the trunk to the feet. So a leg fault is usually a trunk or timing fault.

| You see, or `check` says | Change |
| --- | --- |
| `joints`: a leg is too straight, or "cannot reach" | less `reach`, or a lower trunk: `body.z` more negative at that moment |
| `joints`: carpus or hock folds too far | less `lift`, `fold` or `push` |
| `joints`: elbow closes too far | more `scapula`, less `crouch` |
| `slide` in the game but not here | the game moves at another speed than `speed` in the JSON file |
| `sides`: left and right swing together | move `phase` of one of the pair by .1 or more |
| `back`: stiff in the gallop | more `body.flex`: plus rounds (feet gathered), minus hollows (feet reaching) |
| `belly` wobbles | run `skin` first. Clips made on the raw skin keep the fault |
| `pops`: one frame jumps | a leg near its full length snaps. Lower the trunk there |
| `seam` | for your own clips: the last frame must be the first pose |
| `joins`: start, stop or jump does not meet its neighbour | rebuild all clips together, not one with `--clips` |
| Looks heavy or slow | shorter `seconds`, less `duty` |
| Floats | less `lift`, more `duty`, `body.z` lower in mid-stance |
| Rocking horse | trunk `pitch` too large, `flex` too small |
| `cross`: legs pass through each other | `narrow` closer to 1. `animate` already lets a swinging foot step around; it says so |
| `tears`, `leaks` | run `skin` again. Clips made on the raw skin keep the fault |
| Feet cross or straddle, from behind | `narrow`: 1 keeps the standing width, 0 puts all feet on one line |

Units: `seconds` for a cycle. `phase` and `duty` are shares of a cycle; phase 0 is the moment the left hind foot lands. `reach`, `lift` and `body.z` are fractions of hip height. Angles are degrees. `body` curves are `[phase, value]` pairs and loop smoothly.

**What the checks can miss.** Very small faults in fast gaits. `selftest` breaks good clips on purpose, and these are the smallest one-frame jumps of a joint it noticed: walk 3 to 7 degrees, trot 3 to 12, horse gallop 7 to 12, wolf gallop 12 to 22. They also cannot judge weight, mood or timing. That is why you look.
