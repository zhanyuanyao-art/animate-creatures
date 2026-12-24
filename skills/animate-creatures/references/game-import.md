# Into the game

`export` writes `OUT.glb` and `OUT.clips.json`. Run `check OUT.glb` and `preflight OUT.glb` before you import.

## What the file promises

| | |
| --- | --- |
| Size | metres. `--height` is the **hip height** (top of the hind leg), not the head |
| Facing | front along +Z, up +Y, the animal's left is +X |
| Origin | on the ground between the four feet. It is also the point the animal turns around |
| Clip names | `idle walk trot gallop walk_start walk_stop walk_trot trot_walk trot_gallop gallop_trot turn_left turn_right jump lie_down lie get_up`. Also `swim` for deer and cattle, `sit_down sit sit_up eat` for cat, wolf, dog and fox, `loaf_down loaf loaf_up` (lying on folded paws) for the cat |
| Loops | `idle walk trot gallop turn_left turn_right lie sit loaf swim`. First and last pose are the same. The rest play once |
| Moving forward | the clips stay **in place**. Your code moves the animal, with the speed in the JSON file |
| Triangles | 30,000 (`--faces`). For many animals on a phone, try 8,000 to 15,000 and look at it |
| Textures | JPEG, at most 1024 (`--texture`) |
| Bones per vertex | at most 4 |
| Compression | `--draco` shrinks the mesh; the game then needs a Draco decoder. Animations are not packed by it. If you pack further with another tool, run `preflight` before that |

## Why feet slide, and what to do

The feet stand still only if the animal moves at exactly the speed the clip was made for. `OUT.clips.json` has, for every clip:

- `speed`: metres per second, for loops. `turn_deg_per_s`: plus is left.
- `path`: only for clips that change speed (start, stop, change of gait, jump). `[forward, left, turn]` at every 1/60 second, counted from where the animal stands when the clip begins.
- `mouth`: only for `eat`, how high the mouth is above the ground at the lowest point, in metres. Put the food at that height. A model with a short neck does not get all the way down.
- `footfalls`: the seconds at which each foot lands. Use them for sound and dust.
- `from`, `to`: which clip fits before and after.
- `soles` (once per file): the front and rear edge of each sole when the animal stands, in the axes of the file.

To go faster than the clip, play it faster **and** move faster by the same factor. For more than about 20 percent, change gait instead.

**To change gait, play the clip made for it**: from the walk `walk_trot`, then the trot, and so on. Start it when the running loop reaches its end, move the animal along `path`, and go on with the loop named in `to`. The feet then stay planted all the way. From walk to gallop, go through the trot. If you blend two gaits instead, use the same share of the cycle for both and change over within a fraction of a stride; feet slide during the blend.

## Three.js: run and tested

[`assets/game/quadruped.js`](../assets/game/quadruped.js) is the part to copy: it plays the clips in the right order and moves the animal. The [repository](https://github.com/zhanyuanyao-art/animate-creatures) has a complete small page around it. To run that, clone the repository, and from its top folder:

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

Open `http://localhost:8000/examples/threejs/`. Keys: W walk, Shift+W trot, G gallop, A and D turn, Space jump, L lie down, C sit, F folded paws, E eat (if the animal can).

```js
const gltf = await new GLTFLoader().loadAsync('wolf.glb')
const data = await (await fetch('wolf.clips.json')).json()
const wolf = new Quadruped(gltf, data)
scene.add(wolf.root)
wolf.want.gait = 'gallop'          // each frame: wolf.update(dt)
wolf.sit()                         // also lie(), eat(), rest('loaf'); rest(null) gets up. They wait until it stands still
```

`node examples/threejs/test.mjs` plays everything without a window and measures the feet in the page. The steady gaits and the changes between them slide at most 0.06 hip heights. Going into and out of a walking turn is a short blend, where a foot can slide up to about 0.1; the test prints it and does not judge it.

Three.js removes dots from bone names (`frontUpr.L` becomes `frontUprL`). Draco files need `loader.setDRACOLoader(...)`.

## Unity, Unreal, Godot: NOT RUN

The same file should work in all three, but we have not run it there. Treat this as a starting list, and test on a patterned floor first.

**Godot 4.** Imports `.glb` directly. Godot treats +Z as the front of a model ([docs](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/model_export_considerations.html)), which is what we write. Clips loop on import only if the name starts or ends with `loop` or `cycle` ([docs](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html)); ours do not, so set `loop_mode` on the looping clips in code or in the import settings. Move a `CharacterBody3D` with `speed` from the JSON file.

**Unity.** The glTFast package (`com.unity.cloud.gltfast`) imports `.glb`. Its [feature list](https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.0/manual/features.html) (6.0) shows skins and the legacy animation system as supported and does not mark Mecanim as supported, so plan for the `Animation` component or convert the clips. Set Loop for the looping clips yourself. Check which way the animal faces after import. Leave root motion off and move the object from code.

**Unreal.** The editor imports `.glb` ([docs](https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-gltf-files-into-unreal-engine)). The page does not say how skeletal animation, units or facing are handled. After import, check that the animal has its real height in centimetres and that its nose points along the actor's forward arrow (+X); turn the mesh component if not. Leave root motion off and set the walk speed from the JSON file.

**FBX.** `export ... --fbx` also writes `OUT.fbx`, with the same size, origin and clip names and the textures inside. We read it back into Blender and ran `check` on it: same result as the GLB. `preflight` reads only the GLB. Prefer the GLB where the engine takes both.
