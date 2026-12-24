# A species with no file

1. **Body form.** Find a square side photograph of a standing animal, taken from far away. Read off, as fractions of the height at the shoulder: ground to chest, body length, elbow, carpus, stifle and hock height, leg thickness. Two animals are better than one. Look for published body measurements too; farm and dog breeds have many.
2. **Motion.** Look for papers with stride time, duty factor (share of the stride a foot is down), order of the feet and joint angles. Open the source; do not quote a number from a search result. Muybridge's *Animal Locomotion* (1887) has photo series of many animals and is in the public domain.
3. **Write the file.** Start from the nearest relative and list only what differs:

```json
{
  "extends": "wolf",
  "_about": "Red fox. ...",
  "proportions": {"body_length": {"range": [0.95, 1.15], "label": "P"}, "_source": "which photograph"},
  "gaits": {"walk": {"seconds": 0.6}},
  "sources": {"walk": "M: paper, table"}
}
```

`extends` borrows everything else, so name it honestly: borrowed values are **I** for your species.

Labels: **M** printed in a source you opened. **P** read by eye off a photograph or a curve. **I** inferred. No measurement found: write that, and leave the number out or label it I.

4. Lying down and rising: find out which end goes first. It differs between animals that look alike.
5. Run the whole order of work, then compare the sheets with a photo series.

Not covered: animals that hop with both hind legs (rabbit, kangaroo), sprawling animals (lizard, crocodile), elephants, six or more legs.
