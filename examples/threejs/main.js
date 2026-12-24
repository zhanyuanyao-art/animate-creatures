// A small page to try the animals. Keys: W walk, Shift+W trot, G gallop, A and D turn, Space jump, L lie down, C sit, F fold the paws under, E eat.
// ?animals=horse,wolf picks the files in ../models (or ?path=/some/folder/). ?test=1 stops the clock so that a script can step it.
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { Quadruped } from '../../skills/animate-creatures/assets/game/quadruped.js'

const q = new URLSearchParams(location.search)
const names = (q.get('animals') ?? 'horse,cattle,wolf,cat').split(',')
const path = q.get('path') ?? '../models/'
const $ = (id) => document.getElementById(id)

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: q.has('test') })
renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
renderer.shadowMap.enabled = true
renderer.toneMapping = THREE.ACESFilmicToneMapping
document.body.prepend(renderer.domElement)

const scene = new THREE.Scene()
scene.background = new THREE.Color('#dcdacf')
scene.fog = new THREE.Fog('#dcdacf', 18, 60)
scene.add(new THREE.HemisphereLight('#fffdf5', '#8d8672', 2.2))
const sun = new THREE.DirectionalLight('#fff3dc', 3)
sun.castShadow = true
sun.shadow.mapSize.set(2048, 2048)
Object.assign(sun.shadow.camera, { left: -6, right: 6, top: 6, bottom: -6, near: 1, far: 40 })
sun.shadow.normalBias = .03
scene.add(sun, sun.target)
// One tile is one metre. A pattern on the ground shows at once whether the feet slide.
const tile = document.createElement('canvas')
tile.width = tile.height = 256
const pen = tile.getContext('2d')
pen.fillStyle = '#a39c84'; pen.fillRect(0, 0, 256, 256)
pen.strokeStyle = '#7d765f'; pen.lineWidth = 5; pen.strokeRect(0, 0, 256, 256)
const map = new THREE.CanvasTexture(tile)
map.colorSpace = THREE.SRGBColorSpace
map.wrapS = map.wrapT = THREE.RepeatWrapping
map.repeat.set(2000, 2000)
map.anisotropy = renderer.capabilities.getMaxAnisotropy()
const ground = new THREE.Mesh(new THREE.PlaneGeometry(2000, 2000), new THREE.MeshStandardMaterial({ map, roughness: 1 }))
ground.rotation.x = -Math.PI / 2
ground.receiveShadow = true
scene.add(ground)

const camera = new THREE.PerspectiveCamera(35, 1, .1, 200)
const view = { yaw: Number(q.get('yaw') ?? 65) * Math.PI / 180, pitch: .2, far: 1 }
const animals = []
let me = null

async function load(name) {
  const [gltf, data] = await Promise.all([
    new GLTFLoader().loadAsync(`${path}${name}.glb`),
    fetch(`${path}${name}.clips.json`).then((r) => { if (!r.ok) throw new Error(`${name}.clips.json: ${r.status}`); return r.json() }),
  ])
  const a = new Quadruped(gltf, data)
  a.name = name
  return a
}

function pick(a) {
  me = a
  for (const o of animals) { o.root.visible = o === a }
  buttons()
}

// ---- controls
const RESTS = ['lie', 'sit', 'loaf']               // not every animal has all three
const held = new Set()
function act(what) {
  if (what === 'jump') me.jump()
  else if (RESTS.includes(what)) me.rest(me.restAsked === what ? null : what)
  else if (what === 'eat') me.eat()
  else if (what === 'stand') me.want.gait = null
  else if (what === 'left' || what === 'right') me.want.turn = me.want.turn === (what === 'left' ? 1 : -1) ? 0 : what === 'left' ? 1 : -1
  else me.want.gait = what
  buttons()
}
function buttons() {
  const on = { [me.want.gait ?? 'stand']: 1, left: me.want.turn > 0, right: me.want.turn < 0, [me.restAsked]: 1 }
  const words = ['stand', 'walk', 'trot', 'gallop', 'left', 'right', 'jump', ...[...RESTS, 'eat'].filter((w) => me.has(w))]
  $('bar').replaceChildren(...[...animals.map((a) => [a.name, () => pick(a), a === me]), ...words.map((w) => [w, () => act(w), on[w]])].map(([t, f, p]) => {
    const b = document.createElement('button')
    b.textContent = t; b.onclick = f; b.setAttribute('aria-pressed', !!p)
    return b
  }))
}
addEventListener('keydown', (e) => {
  if (e.repeat) return
  held.add(e.code)
  if (e.code === 'Space') { e.preventDefault(); act('jump') }
  const what = { KeyL: 'lie', KeyC: 'sit', KeyF: 'loaf', KeyE: 'eat' }[e.code]
  if (what) act(what)
  keys()
})
addEventListener('keyup', (e) => { held.delete(e.code); keys() })
addEventListener('blur', () => { held.clear() })
function keys() {
  if (!me) return
  me.want.gait = held.has('KeyG') ? 'gallop' : held.has('KeyW') ? (held.has('ShiftLeft') || held.has('ShiftRight') ? 'trot' : 'walk') : null
  me.want.turn = (held.has('KeyA') ? 1 : 0) - (held.has('KeyD') ? 1 : 0)
  buttons()
}
renderer.domElement.addEventListener('pointermove', (e) => {
  if (!e.buttons) return
  view.yaw -= e.movementX * .006
  view.pitch = THREE.MathUtils.clamp(view.pitch + e.movementY * .004, .03, 1.2)
})
renderer.domElement.addEventListener('wheel', (e) => { view.far = THREE.MathUtils.clamp(view.far * (1 + e.deltaY * .001), .4, 4) }, { passive: true })

// ---- the loop
const eye = new THREE.Vector3()
let heading = 0                                   // the camera turns with the animal, a little behind it
function draw(k = 1) {
  heading += Math.atan2(Math.sin(me.root.rotation.y - heading), Math.cos(me.root.rotation.y - heading)) * k
  const yaw = view.yaw + heading
  const p = me.root.position, H = me.data.hip_height, far = H * 5.6 * view.far * Math.max(1, 1.25 / camera.aspect), at = eye.set(p.x, H * .72, p.z)
  camera.position.set(at.x + Math.sin(yaw) * Math.cos(view.pitch) * far, at.y + Math.sin(view.pitch) * far, at.z + Math.cos(yaw) * Math.cos(view.pitch) * far)
  camera.lookAt(at)
  sun.position.set(p.x + 5, 11, p.z + 3); sun.target.position.copy(p)
  renderer.render(scene, camera)
  $('info').textContent = `${me.name}: ${me.state === 'once' ? me.once.name.replace('_', ' ') : me.state === 'move' ? Object.keys(me.weights).join(' + ') : me.state}, ${me.speed.toFixed(1)} m/s`
}
function size() {
  renderer.setSize(innerWidth, innerHeight)
  camera.aspect = innerWidth / innerHeight
  camera.updateProjectionMatrix()
}
addEventListener('resize', size)
size()

try {
  for (const n of names) { const a = await load(n); animals.push(a); scene.add(a.root) }
  pick(animals[0])
  if (q.has('test')) {
    window.game = { animals, pick, act, draw, view, step(seconds, dt = 1 / 60) { let s; for (let t = 0; t < seconds - 1e-9; t += dt) { me.update(dt); s = me.measureSlide() } return s } }
    draw()
  } else {
    const clock = new THREE.Clock()
    renderer.setAnimationLoop(() => { const dt = Math.min(clock.getDelta(), .05); me.update(dt); draw(1 - Math.exp(-dt * 1.5)) })
  }
} catch (e) {
  $('error').hidden = false
  $('error').textContent = `The page could not load an animal (${e.message}). Serve the top folder of the repository over http, for example: python3 -m http.server 8000 --bind 127.0.0.1, then open http://localhost:8000/examples/threejs/`
  if (q.has('test')) window.failed = e.message
}
