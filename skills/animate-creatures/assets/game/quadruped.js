// Moves an animal exported by "creature.py export". The clips stay in place; this class carries the animal
// forward at the speed each clip was made for, which is what keeps the feet from sliding.
import { AnimationMixer, LoopOnce, LoopRepeat, PropertyBinding, Vector3 } from 'three'

const RAD = Math.PI / 180
const GAITS = ['walk', 'trot', 'gallop']
const RESTS = { lie: ['lie_down', 'get_up'], sit: ['sit_down', 'sit_up'], loaf: ['loaf_down', 'loaf_up'] }      // resting pose: the way into it and out of it
const CURVE = 30                                  // degrees per second when trotting or galloping: there is no turning clip at speed

export class Quadruped {
  /** gltf: what GLTFLoader gives. data: the parsed NAME.clips.json next to the .glb. */
  constructor(gltf, data) {
    this.root = gltf.scene                       // origin on the ground between the feet, front along +Z
    this.data = data
    this.mixer = new AnimationMixer(this.root)
    this.actions = {}
    for (const clip of gltf.animations) {
      const a = (this.actions[clip.name] = this.mixer.clipAction(clip))
      a.setLoop(data.clips[clip.name]?.loop ? LoopRepeat : LoopOnce, Infinity)
      a.clampWhenFinished = true
      a.play()
      a.paused = true                            // time is set by hand below, so that blended gaits stay in step
      a.setEffectiveWeight(0)
    }
    this.root.traverse((o) => {
      if (o.isSkinnedMesh) { o.frustumCulled = false; o.castShadow = true }
    })
    this.want = { gait: null, turn: 0 }           // gait: null, 'walk', 'trot' or 'gallop'. turn: -1 right to 1 left
    this.state = 'idle'                           // idle, move, once, or the name of a resting pose
    this.time = 0
    this.phase = 0                                // 0 = the first hind foot lands, in every gait
    this.weights = { idle: 1 }                    // what is shown now
    this.jumpAsked = false
    this.restAsked = null                         // null, 'lie', 'sit' or 'loaf'
    this.eatAsked = false
    this.speed = 0
    this.swapping = false
    this.feet = this.#feet()
    this.update(0)
  }

  has(name) { return name in this.actions && name in this.data.clips }
  jump() { this.jumpAsked = this.has('jump') && this.want.gait !== null }
  /** pose: 'lie', 'sit', 'loaf', or null to get up. Not every animal has every pose: ask has('sit') first. */
  rest(pose) { this.restAsked = pose && this.has(pose) ? pose : null }
  lie(down = true) { this.rest(down ? 'lie' : null) }
  sit(down = true) { this.rest(down ? 'sit' : null) }
  /** Head down for a few bites, once. The muzzle ends up data.clips.eat.mouth above the ground. */
  eat() { this.eatAsked = this.has('eat') && this.want.gait === null }

  update(dt) {
    this.#next(dt)
    const total = Object.values(this.weights).reduce((a, b) => a + b, 0) || 1
    for (const [name, a] of Object.entries(this.actions)) a.setEffectiveWeight((this.weights[name] ?? 0) / total)
    this.mixer.update(0)
  }

  #next(dt) {
    if (this.state === 'once') this.#once(dt)
    else if (this.state === 'move') this.#move(dt)
    else this.#rest(dt)
  }

  // ---- standing, and resting poses
  #rest(dt) {
    const name = this.state
    this.speed = 0
    this.time = (this.time + dt) % this.data.clips[name].seconds
    this.actions[name].time = this.time
    this.#fade({ [name]: 1 }, dt, .2)
    if (this.want.gait) { this.restAsked = null; this.eatAsked = false }
    if (RESTS[this.state]) { if (this.restAsked !== this.state) this.#start(RESTS[this.state][1], 'idle') }      // from one pose to another it stands up first
    else if (this.restAsked) this.#start(RESTS[this.restAsked][0], this.restAsked)
    else if (this.eatAsked) { this.eatAsked = false; this.#start('eat', 'idle') }
    else if (this.want.gait) this.has('walk_start') ? this.#start('walk_start', 'move') : this.#enter('move')
  }

  // ---- a clip that plays once and carries its own path: start, stop, jump, lying down, sitting down, eating
  #start(name, next, late = 0) {                  // late: seconds since the clip should have begun, a part of one frame
    this.state = 'once'
    this.once = { name, next, into: name === 'jump' ? 'gallop' : this.data.clips[name].to, t: 0, from: this.root.position.clone(), yaw: this.root.rotation.y }
    this.#once(late)
  }

  #once(dt) {
    const o = this.once, clip = this.data.clips[o.name], end = clip.seconds
    const over = Math.max(0, o.t + dt - end)
    o.t = Math.min(end, o.t + dt)
    this.actions[o.name].time = o.t
    this.weights = { [o.name]: 1 }                // no fade: the clip begins and ends on the pose of its neighbours
    if (clip.path) {
      // [forward, left, turn] in metres and degrees, one entry per 1/60 second
      const x = (o.t / end) * (clip.path.length - 1), i = Math.min(Math.floor(x), clip.path.length - 2), k = x - i
      const [f, l, turn] = clip.path[i].map((v, j) => v + (clip.path[i + 1][j] - v) * k)
      const s = Math.sin(o.yaw), c = Math.cos(o.yaw), before = this.root.position.clone()
      this.root.position.set(o.from.x + s * f + c * l, o.from.y, o.from.z + c * f - s * l)
      this.root.rotation.y = o.yaw + turn * RAD
      if (dt > 0) this.speed = before.distanceTo(this.root.position) / dt
      if (GAITS.includes(clip.from) && GAITS.includes(clip.to) && this.want.turn) {      // keep a wide curve while the gait changes
        const y = o.yaw = o.yaw + this.want.turn * CURVE * RAD * dt
        this.root.rotation.y = y + turn * RAD
        o.from.set(this.root.position.x - Math.sin(y) * f - Math.cos(y) * l, o.from.y, this.root.position.z - Math.cos(y) * f + Math.sin(y) * l)
      }
    }
    if (o.t >= end) {
      this.#enter(o.next)
      if (over > 0) this.#next(over)              // the rest of this frame belongs to the clip that follows
    }
  }

  #enter(state) {
    this.state = state
    this.time = 0
    this.phase = 0
    if (state === 'move') this.weights = { [GAITS.includes(this.once?.into) ? this.once.into : 'walk']: 1 }
    else this.weights = { [state]: 1 }
    for (const n of Object.keys(this.weights)) this.actions[n].time = 0
  }

  // ---- walk, trot, gallop
  #move(dt) {
    const clips = this.data.clips
    let gait = this.jumpAsked ? 'gallop' : this.want.gait ?? 'walk'
    const turn = this.want.turn
    // go through the gaits in order: walk, trot, gallop, and back
    const now = GAITS.findIndex((g) => g === this.#main()), goal = GAITS.indexOf(gait)
    if (Math.abs(goal - now) > 1) gait = GAITS[now + Math.sign(goal - now)]
    // the clip that goes from one gait into the next keeps every planted foot still; blending the two gaits would let them slide
    const change = gait !== GAITS[now] && this.has(`${GAITS[now]}_${gait}`) && `${GAITS[now]}_${gait}`
    if (change) gait = GAITS[now]
    const target = {}
    const side = turn > 0 ? 'turn_left' : 'turn_right'
    if (gait === 'walk' && turn && !change && this.want.gait && this.has(side)) { target[side] = Math.abs(turn); target.walk = 1 - Math.abs(turn) } else target[gait] = 1
    // trot and gallop swap while the feet are off the ground, just before the cycle begins again
    const quick = [this.#main(), gait].includes('gallop') && this.#main() !== gait
    if (!quick || this.phase > .8 || this.swapping) { this.swapping = quick; this.#fade(target, dt, quick ? .14 : .3) }

    // one shared phase for every clip shown, so that the same feet are down in all of them
    let total = 0, speed = 0, stride = 0, yaw = 0
    for (const [n, w] of Object.entries(this.weights)) {
      const c = clips[n]
      total += w; speed += w * c.speed; stride += w * c.speed * c.seconds; yaw += w * (c.turn_deg_per_s ?? 0)
    }
    speed /= total; stride /= total; yaw /= total
    if (gait !== 'walk') yaw += turn * CURVE
    this.speed = speed
    // clips that play once leave the loop exactly where it begins, or a leg would jump
    const shown = Object.entries(this.weights).filter(([, w]) => w > .02).map(([n]) => n)
    const only = (g) => shown.every((n) => n === g)
    const leave = change ? only(gait) && change : this.jumpAsked ? only('gallop') && 'jump' : !this.want.gait && only('walk') && 'walk_stop'
    let late = 0
    this.phase += (dt * speed) / stride
    if (this.phase >= 1) {
      this.phase -= 1
      if (leave) { late = (this.phase * stride) / speed; dt -= late; this.phase = 0 }
      else this.swapping = false
    }
    for (const n of Object.keys(this.weights)) this.actions[n].time = this.phase * clips[n].seconds
    const half = this.root.rotation.y + (yaw * RAD * dt) / 2
    this.root.position.x += Math.sin(half) * speed * dt
    this.root.position.z += Math.cos(half) * speed * dt
    this.root.rotation.y += yaw * RAD * dt

    if (late > 0) {
      if (leave === change) this.#start(change, 'move', late)
      else if (leave === 'jump') { this.jumpAsked = false; this.#start('jump', 'move', late) }
      else this.has('walk_stop') ? this.#start('walk_stop', 'idle', late) : this.#enter('idle')
    }
  }

  #main() {
    const [n] = Object.entries(this.weights).sort((a, b) => b[1] - a[1])[0]
    return GAITS.includes(n) ? n : 'walk'
  }

  #fade(target, dt, seconds) {
    const k = dt / seconds, out = {}
    for (const n of new Set([...Object.keys(this.weights), ...Object.keys(target)])) {
      const a = this.weights[n] ?? 0, b = target[n] ?? 0
      const w = Math.abs(b - a) <= k ? b : a + Math.sign(b - a) * k
      if (w > 0) out[n] = w
    }
    this.weights = out
  }

  // ---- for the test page: how far each planted foot slides over the ground
  #feet() {
    const node = []
    this.root.traverse((o) => { if (o.userData.creature_map) node.push(JSON.parse(o.userData.creature_map)) })
    const map = node[0], H = this.data.hip_height
    this.root.updateMatrixWorld(true)
    return map ? Object.entries(map.legs).map(([leg, joints]) => {
      const bone = this.root.getObjectByName(PropertyBinding.sanitizeNodeName(joints.toe ?? Object.values(joints).at(-1)))      // Three.js drops the dots from bone names
      const at = bone.getWorldPosition(new Vector3())
      const edges = this.data.soles?.[leg]?.map((p) => new Vector3(...p)) ?? [new Vector3(at.x, 0, at.z + .02 * H), new Vector3(at.x, 0, at.z - .02 * H)]
      const sole = edges.map((p) => bone.worldToLocal(p))      // front and rear edge of the sole, stuck to the bone
      return { leg, bone, sole, last: null, slid: new Vector3(), worst: 0 }
    }) : []
  }

  /** Call after each update. Returns the longest slide so far, in hip heights, per leg. */
  measureSlide() {
    const H = this.data.hip_height
    this.root.updateMatrixWorld(true)
    for (const f of this.feet) {
      const p = f.sole.map((v) => f.bone.localToWorld(v.clone())), low = Math.min(...p.map((v) => v.y)) < .004 * H
      if (low && f.last) {
        const j = p[0].y + f.last[0].y < p[1].y + f.last[1].y ? 0 : 1      // the end of the foot that is on the ground
        const step = p[j].clone().sub(f.last[j]); step.y = 0
        f.slid.add(step)
        f.worst = Math.max(f.worst, f.slid.length() / H)
      } else f.slid.set(0, 0, 0)
      f.last = low ? p : null
    }
    return Object.fromEntries(this.feet.map((f) => [f.leg, +f.worst.toFixed(3)]))
  }

  resetSlide() { for (const f of this.feet) { f.worst = 0; f.last = null; f.slid.set(0, 0, 0) } }
}
