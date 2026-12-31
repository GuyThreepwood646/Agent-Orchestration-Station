# Game feel techniques
Engine-neutral rules, each with its reason. Unity names are where the same thing lives in Unity. Numbers are starting points: a measured target in docs/feel/targets.md replaces them.

## Effects: phases over a life

**Give every effect phases.** Anticipation, burst, sustain or travel, fade, remains. One curve from on to off reads as a decal switched on. Each phase has its own size, brightness, speed and colour. (Unity: separate Particle System sub-emitters, or VFX Graph contexts per phase.)

**Start small and hot, then cool.** The first frame or two is nearly white and compact; it spreads as it shifts through a saturated colour to a dark, desaturated end. Real energy loses brightness as it spreads, and the eye reads that fall as power. (Unity: colour-over-lifetime gradient with HDR intensity at the start only; Bloom threshold set so only the hot part blooms.)

**Grow fast, fade slow.** Most of the expansion happens in the first 0.05 to 0.15 s, the tail runs several times longer. Equal in and out looks like a balloon.

**Put dark next to bright.** Smoke, shadow or a dark rim beside the flash makes it look brighter than raising its intensity would, and keeps it readable on a light background. Additive-only effects vanish over snow or sky.

**Design the silhouette.** Judge the effect as a black shape at gameplay size: a star, an arc, a fan along the hit direction. Round soft blobs are interchangeable and say nothing about direction. A strong outline survives motion and clutter.

**Light the world, not only the sprite.** A flash that lights the floor, the attacker and the target ties the effect to the scene. A short point light or a brief tint of the hit object is often enough; fade it faster than the particles. (Unity: an animated Light with a range curve, or a flash property on the material via MaterialPropertyBlock.)

**Leave something behind.** Scorch, crack, debris, dust, dents, smoke that drifts. Remains tell a player who looked away what happened and give the hit weight. Cap their count and life so they do not pile up.

**Vary within a family.** Randomise rotation, scale and a few frames of timing so repeats do not stamp, but keep colour and shape per meaning so the player can still tell a parry from a hit.

**Scale with the event.** A light hit must be visibly less than a heavy one in size, time and sound. If everything is maximal, nothing is. Keep threats and the player's own position readable through the biggest effect.

## Impacts

Read an impact as six beats. Missing one is usually why a hit feels weak.

1. **Announcement.** The pose, sound or glint before the hit. It lets the player read and time it, and makes the hit expected and therefore satisfying. Long for heavy or dangerous moves, short for light ones.
2. **Contact.** One frame where the two things visibly touch. Put the flash, sound and damage on that exact frame, not the frame the logic decided it.
3. **Resistance.** Stall what is involved (attacker's weapon or limb and the target) for a few hundredths of a second, often 0.03 to 0.12 s, longer for heavier. Stall only those: freezing the whole game drops input and reads as a stutter, except for rare, deliberate finishers. The stall is what tells the player something solid was hit. (Unity: set the two Animators' speed to 0 and hold their movement; Time.timeScale only for the rare global freeze, with unscaled time for UI and effects.)
4. **Failure at the end of the stall.** The thing breaks, bends or gives way when the stall ends, not at contact. Contact, strain, then break reads as force overcoming resistance; breaking at contact reads as fragile.
5. **Flight from the hit and the mass.** Launch direction follows the blow and the point struck; speed and spin follow mass. Light things fly fast and spin, heavy things move a short way and slam. Identical pop-up for everything reads as a script.
6. **Aftermath.** Settle, bounce, dust on landing, a reaction animation that recovers. The recovery length is also gameplay: state how long the target cannot act.

**Camera.** A short shake or kick along the hit direction, decaying fast (about 0.1 to 0.3 s), scaled with the hit and never enough to lose the target. Offer a setting to reduce or turn off shake and flashes. (Unity: Cinemachine Impulse Source on the hit, Impulse Listener on the camera.) A small zoom or tilt for the rare big moment only.

**Hit flash and deform.** A one or two frame flash and a squash or bend of the target show which thing was hit when several overlap.

## Frame rate independence

**Time in seconds, never in frames.** A stall of "6 frames" is 0.2 s at 30 fps and 0.04 s at 144. Store times in seconds; convert at use.

**Integrate with delta time, or in the fixed step.** Movement, spring and damping that ignore the step feel different on each machine. For smoothing use 1 - exp(-rate * dt), not a constant lerp factor per frame. (Unity: physics in FixedUpdate, read input in Update and carry it over, interpolate Rigidbodies.)

**Do not let short events fall between frames.** Hit windows and input windows must be checked over the interval since the last update, not only at the instant of a frame.

**Test at 30, 60 and 144.** Same jump height, same dash distance, same stall and the same attacks connecting. (Unity: Application.targetFrameRate with vSyncCount 0.)

## The controlled character or vehicle

**Never frozen.** During attack, hit reaction, landing or menu-free waiting, something of the controlled thing still moves or answers: breathing, recoil, a turn, a buffered input acknowledged. A frozen avatar reads as a hung game. Where the design roots the character, show the effort of being rooted.

**Power comes from the whole body.** A blow starts in the feet and hips, passes through the torso and arrives at the hand last; on recoil the order reverses. Moving only the arm looks like waving. The head and the loose parts lag and overshoot. (Unity: Animation Rigging for aim and follow-through layers on top of clips.)

**Screen size is power.** The same motion reads stronger when it covers more of the screen: stretch, a longer arc, a trail, a lunge toward the camera, a pose that breaks the standing silhouette. A move that stays inside the body's idle outline is invisible at play distance.

**Key poses are tunable data.** Anticipation, contact, follow-through and recovery poses, their times and the root distance live in data a designer can change while playing. Feel is found by many small tries; code edits make each try too slow. (Unity: ScriptableObjects and AnimationCurves; hit windows as animation events or data, not Invoke delays.)

**State the input rules.** For each action write down: can it cancel others and from which moment; is early input buffered (for how long) or dropped; is there grace after leaving a ledge or after a window closes. Common starting points: buffer 0.1 to 0.15 s, ledge grace 0.08 to 0.12 s. Unstated rules become "the game ate my input". Choosing to drop is fine if the player can learn it.

**Respond first, finish later.** The first visible change and a sound come within about 100 ms of input, even when the hit itself is slow.

**Shape the curve.** Start a dash or jump fast and end it soft, make the fall faster than the rise, give landing a small squash. Constant speed reads as a slide.

## Opponents

**Readable before they are dangerous.** Each attack has its own pose, sound and timing, visible from the player camera at gameplay size. A death the player could not see coming feels like a bug.

**Take turns.** In a group, let only one or a few attack at once while the others circle, threaten or recover; hand out attack tokens. It keeps the fight readable and the player's response meaningful.

**React to the player.** Flinch, stagger, lose footing, look toward the threat. An opponent that keeps its plan through a heavy hit makes the hit feel like nothing.

**Offscreen threats announce themselves.** Sound or an edge marker, or do not attack from offscreen.

## Sound

**Layer a hit.** Transient click or crack (timing), body thud (weight), material (what was hit), tail (space). Each does a different job; one stretched sample does them badly. Vary pitch and sample a little per play.

**No sound without a source.** Every sound has something on screen or a clear place it comes from, and every large visible event has a sound. An unexplained noise sends the player looking; a silent impact feels hollow.

**Sync to contact, not to the animation start.** The ear notices a late sound sooner than the eye notices a late flash.

**Leave room.** A brief duck of music and ambience under a big hit, and a limit on how many copies of one sound play at once, keep the important one audible.

## Comparing against a reference

Compare sequences, frame by frame from the contact frame, not single stills and not memory. Check in this order: timing of the beats, how far things move, size of the effect on screen, brightest frame and core size, what remains, camera, sound. Timing differences usually matter most and cost least to fix.
