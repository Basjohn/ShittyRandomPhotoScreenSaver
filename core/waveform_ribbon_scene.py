"""Plain waveform scene inputs. No Qt, GL resources, clocks or preset store."""
from __future__ import annotations
from dataclasses import dataclass, field
import math
from core.ribbon_style import RibbonMaterial, RibbonSparks, RibbonStrays
from core.settings import framed_camera as fc
from core.settings.waveform_ribbon_camera import GROUNDED_ORBIT, YAW_SPAN, FOV_RANGE

SPEC = fc.FramedCameraSpec(
    prefix='waveform_ribbon_', pivot=(0., 2., 0.), orbit_distance=80., pitch_base_degrees=-15.,
    pitch_span_degrees=60., yaw_span=YAW_SPAN, tilt_range=(-.5, .5), eye_center=(0., 8., 0.), eye_half=(120., 8., 120.),
    clearance=.4, offset_scale=(120., 8., 120.), travel_speed=16.,
    floor_hook='core.settings.waveform_ribbon_camera:floor',grounded_orbit=GROUNDED_ORBIT,fov_range=FOV_RANGE,
    context_suffixes=('camera_raise','camera_shift','camera_depth'))

PALETTE = (((0., .52, 1.), (0., .22, 1.)),    # cyan -> electric blue
           ((.03, .08, 1.), (.24, .025, 1.)),  # blue -> violet
           ((.38, .006, 1.), (1., .012, .62))) # violet -> magenta


def mist_uniforms(centre_xz=(0., 0.), radii_xz=(30., 3.), falloff=.6, floor_thickening=1.5, thickening_height=1.5,
                  low_glow=0.):
    """Uniform values for the mist (``rendering.gl_programs.mist.MIST_GLSL``); falloff 0 turns the mist off."""
    values = (*centre_xz, *radii_xz, falloff, floor_thickening, thickening_height)
    if (any(v != v for v in values) or min(radii_xz) <= 0 or falloff < 0 or floor_thickening < 0 or thickening_height < 0
            or not low_glow >= 0):
        raise ValueError('Mist needs finite positive radii and non-negative shape values')
    return dict(uMist=(*centre_xz, *radii_xz), uMistShape=(falloff, floor_thickening, thickening_height, float(low_glow)))


@dataclass(frozen=True)
class Environment:
    backdrop: tuple = (.015, .025, .045)
    # Explicit Off for shared primitive APIs. Waveform has exactly one volume atmosphere when enabled.
    mist: dict = field(default_factory=lambda: mist_uniforms(falloff=0.))


@dataclass(frozen=True)
class Fog:
    """One smooth night medium displaced by the actual rolled, cambered, floor-colliding cloth."""
    density: float = .022
    height: float = 1.1
    clearance: float = .3
    softness: float = .9
    ambient: tuple = (.035, .05, .085)
    light: float = .6
    # Local light compresses toward this radiance (linear, luminance) and keeps this share of the source hue.
    light_ceiling: float = .25
    light_tint: float = .5
    noise: float = .2
    noise_scale: float = .16
    drift: float = .1
    field_span: tuple = (-80., 80., 1024)
    depth_range: tuple = (.3, 300.)
    cell: int = 24
    slices: int = 128
    reflection_cell: int = 32
    reflection_slices: int = 96


#: Reflection Style: the ribbons' light drawn out into columns, a crisp picture of them, that picture softened the higher
#: they hang, or pools of light about their brightest places.
#: Which way a pulse or a bead travels. Both Centre ones are a pair: from the middle to both ends, or from both ends,
#: meeting in the middle and passing through each other.
TRAVEL_WAYS = ('Head To Tail', 'Tail To Head', 'Centre Out', 'Centre In')
REFLECTION_STYLES = STREAKS, MIRROR, SOFT_MIRROR, LIGHT_POOLS = ('Streaks', 'Mirror', 'Soft Mirror', 'Light Pools')


@dataclass(frozen=True)
class Floor:
    """Wet concrete: a legible dark base lit by the mist's light field, and reflected light drawn out into columns.

    At grazing angles a micro-surface tilt toward or away from the viewer moves the reflection a long way vertically
    and a sideways tilt hardly at all: a wet floor shows each light as a long column along the view, broken into
    horizontal bands by the relief, never a blurred mirror. Light near the floor keeps a strong column; light high
    above it spreads over far more floor and stays faint (``column_height``)."""
    albedo: str = 'assets/textures/waveform_floor/concrete_albedo.png'
    roughness: str = 'assets/textures/waveform_floor/concrete_roughness.png'
    height: str = 'assets/textures/waveform_floor/wet_surface_height.png'
    tile: float = 12.               # concrete colour and broad relief patch (world units)
    micro_tile: float = 1.6         # micro relief patch (world units); the same smooth height data, finer
    albedo_gain: float = 1.        # wet concrete is dark
    tint: tuple = (1.,1.,1.)       # linear surface tint, independently of reflection strength
    albedo_bias: float = .5        # preserve filtered material variation at grazing angles
    ambient: tuple = (.4, .4, .45)
    reflection: float = 6.         # reflection strength before Fresnel (look gain)
    # Whether the setting reflects at all, at its quiet or its loud end. It decides what is drawn and sized for the
    # reflection, so music passing through a quiet end of 0 changes neither.
    reflects: bool = True
    style: str = STREAKS            # one of ``REFLECTION_STYLES``
    f0: float = .02                 # water film
    relief: tuple = (.03, .4)       # height amplitude of the broad and micro relief (world units)
    # Reflection offset per unit slope (uv): broad wobble, micro offset across and along the view.
    ripple: tuple = (.25, 0., 0.)
    # Micro facets are many per pixel at this grazing view: their average is a vertical streak (the receiver's
    # roughness footprint), never per-pixel offsets, which aliased into horizontal scanlines. Streak half-length
    # (canonical aperture share; projected from a fixed world length) and the roughness range across the surface (from the broad relief's slope).
    streak: tuple = (.5, .8, 1.)
    spread_most: float = 0.         # the most Reflection Spread gets with the music (the half-length above is the moment's)
    # Column width: reflection mip across the column (min/max over roughness). Broad on purpose: a column a few
    # reflection texels wide flickered at its edges as the sheets moved; a wide one is smooth smeared colour mass.
    lod: tuple = (3.5, 3.5)
    resolution: float = .5          # reflection target scale
    resolution_max_height: int = 360  # reflection target height cap (pixels)
    specular_max_height: int = 1080  # the reflection term is evaluated at most this tall, then read back
    # Column fade toward the camera and its far level; a sparkle threshold above 0 adds wet-film grain (rejected:
    # it read as the mottled wet/dry floor).
    column: tuple = (6., .6, 0.)
    pool: float = 2.5              # restrained source light, so the ground is not a continuous blown-white strip
    # Full strength at this multiple of the mean reflected light; wet-film breakup (0: none, a smooth column; the
    # film is sub-pixel grain at this grazing view and shimmered as light moved under it); power.
    hot: tuple = (2., 0., 1.5)
    # Reflected chroma about its luminance (1 as reflected): the sheets' own hue as coloured mass, not pastel.
    hue: float = 2.4
    # Material legibility at the grazing camera (reflection Off included): albedo variation around its exact mean,
    # and zero-mean shading by the broad relief, so the concrete reads without changing the floor's level.
    contrast: float = 3.
    shading: float = .35
    elongation: float = 3.          # material laid out this many times longer along world z (grazing camera)
    relief_bias: float = .5        # mip bias of the relief read by shading and breakup: broad facets, no hairlines
    # Reflection breakup by the same relief (0 off): facets tilted along the view send the column's light toward or
    # away from the eye, the long horizontal breaks of a grazing wet floor; zero-mean, so the mass keeps its strength.
    breakup: float = .2            # restrained: smooth coloured mass over crisp bands that flicker as light moves
    streak_length: float = 150.     # optical streak half-length (world units) at Reflection Spread 1
    column_height: float = 10.       # reflected light this high (world) keeps a quarter of its column's strength
    # The sheets' local light on the ground, with its depth falloff spread this many times and its peak lowered by
    # the square root: the grazing view otherwise compresses it into one bright seam across the image.
    pool_spread: float = 4.
    # Reflected light compresses smoothly toward this linear luminance (saturating, hue kept): strong preset light
    # reads as coloured mass under the sheets, never a flooded plane.
    glow_limit: float = .5
    # Surface light falls off toward the camera from the sheets' plane over this many world units, to this share far
    # away: dark wet ground in a wide view, legible concrete under the light.
    light_reach: float = 35.
    light_far: float = .5
    # Floor give (0 off: the rigid plane, drawn exactly as before). Where a ribbon's lower edge comes down onto the
    # floor, the wet floor yields in a soft dent instead of the floor-contact map flattening the sheet along a plane:
    # this share of the edge's reach below the contact level is taken by the floor, never deeper than give_depth
    # (soft-capped, all dents together). The dent is reduced once per frame from the published cloth: per world x
    # (give_span) and per ribbon, a Gaussian across z centred under the contact (give_radius plus the contact's own
    # spread), blurred along x (give_blur, Gaussian sigma), so it is as smooth in time as the ribbons themselves.
    give: float = 0.
    give_depth: float = .9
    give_radius: float = .9
    give_blur: float = .7
    give_softness: float = .08      # the reach below the contact level eases in over this (softplus): no threshold
    give_span: tuple = (-80., 80., 1024)
    # Reflection through the dent: reflected light is sought this far (world) along the ray mirrored by the dented
    # surface, so the wet film bends the reflected column into the dent instead of drawing a flat mirror over it.
    give_reach: float = 3.
    # Puddles (N4.d): how high water stands in the floor's hollows (0 none), a hollow's width (world), how ragged the
    # shores are, and how far its ripples tilt it now (their steady level with the beat's on top).
    puddles: float = 0.
    puddle_size: float = 7.
    puddle_edge: float = .6
    ripples: float = 0.
    # Loose stones on the ground between the puddles (N6.7): how many, and how large.
    stones: float = 0.
    stone_size: float = 1.4


@dataclass(frozen=True)
class Flow:  # Lab Plan section 4A: history enters at the head (world +x) and drifts toward the tail
    speed: float = 1.6
    head_hz: float = .33
    phase: float = 4.2             # explicit synthetic start phase, not a second clock
    phase_swell: float = .35       # broad smooth compression/expansion of neighbouring folds
    amplitude_swell: float = .3
    depth_sway: float = 1.
    knot_hz: float = 6.
    shape_tau: float = .45          # per smoothing stage of history-carried shape controls
    head_x: float = 34.
    fade_in: float = 2.5            # seconds of age over which the head fades in
    fade_out: float = 5.            # seconds of age over which the tail fades out
    # Travel direction, the history's one sign: +1 travels toward -x (enters at the right), -1 is its mirror image
    # (enters at the left). Every history computation works on the history axis (head at +head_x, travelling toward
    # -axis), so packets are identical either way; the axis -> world map (world x = direction * axis) is applied once,
    # at the world boundary of the history's consumers (WaveformScene and the Studio's projection).
    direction: float = 1.


def hue_between(a, b) -> tuple:
    """The colour halfway between two in hue (the short way round), at their mean saturation and value, so a
    cyan -> magenta gradient passes through blue, not lavender."""
    import colorsys
    (h0, s0, v0), (h1, s1, v1) = colorsys.rgb_to_hsv(*a), colorsys.rgb_to_hsv(*b)
    if abs(h1 - h0) > .5:
        h1 += -1. if h1 > h0 else 1.
    return colorsys.hsv_to_rgb(((h0 + h1)/2) % 1., (s0 + s1)/2, (v0 + v1)/2)


@dataclass(frozen=True)
class Shaping:
    """Shape and reactivity tuner (Lab Plan section 0, the WR-08 tuner control's model): which energy shapes which
    ribbon property, and how far. A tuner, not a shape builder: the head oscillator (musical history) still draws the
    waves; every target is a smooth function of band-limited history (two smoothing stages of at least
    ``Flow.shape_tau``), so no setting can make a sharp or jagged ribbon."""
    # target -> (quiet, loud): the range its source's 0..1 level sweeps.
    ranges: dict = field(default_factory=lambda: dict(
        width=(.40, .78), width_swell=(.08, .28), twist=(.85, 1.85), emission=(.7, .85), spread=(.32, 1.25),
        amplitude=(.5, 1.2), lift=(-.35, .2), sparkle=(.18, .85), deformation=(.15, .3), arc=(0., 0.),
        tint=(0., 0.)))
    # target -> source (SOURCES); targets not named follow loudness.
    drive: dict = field(default_factory=dict)
    # The bass arc: wave height grows by up to ``arc`` (a target above) where the bass source swells, so a bass
    # passage draws one taller arc that flows along the history (the preset-range board's dominant peak).
    # Synthetic bass timing: (every, length, offset) seconds; a raised cosine, the length about one wave.
    bass: tuple = (12., 3., 0.)
    # ``tint`` is how far each knot takes its ribbon's loud colours (Recipe.ribbon_colours): colour reactivity that
    # flows along the history like the shape does.
    # Per-ribbon character (amplitude, width, wave frequency, phase, light): identical sheets on even phases braid
    # into a regular lattice and sum to white; the mock's sheets differ and cross irregularly.
    characters: tuple = ((1., 1., 1., 0., 1.), (.85, 1.1, .96, 1.1, 1.5), (.72, .75, 1.07, .55, .65))


@dataclass(frozen=True)
class BeadLook:
    """How the Bead looks (``core.waveform_ribbon_beads`` says where it is and how strongly it is lit)."""
    colour: tuple | None = None         # linear rgb of its glass; None: the ribbon's where the bead is
    glow_colour: tuple | None = None    # linear rgb of its glow; None: the bead's
    glow: float = 1.                    # Bead Glow Intensity
    glow_reactivity: float = 1.         # how far the music raises the glow's strength and reach
    clarity: float = .7                 # 0 a softly lit pearl, 1 clear glass
    enabled: bool = False               # the Bead switch: its glass keeps a picture of the ribbons to bend


@dataclass(frozen=True)
class SmokeLook:
    """How the smoke looks (N6.3; ``core.smoke_sheets`` says how it moves)."""
    colour: tuple = (.16, .09, .4)      # linear rgb it cools to
    light: float = 1.                   # how brightly the ribbon's light and its own colour shine in it
    cooling: float = 1.6                # seconds until most of the ribbon's light is gone from it
    strands: float = .6                 # 0 even sheets, 1 mostly fine threads
    body: float = .15                   # how much of what is behind it the thickest smoke hides
    life: float = 7.                    # seconds until it is gone
    length: float = .5                  # how far a wick leans along its ribbon (world units)


@dataclass(frozen=True)
class KeyLight:
    """One far light over the floor (N4.h, Shadow Theatre): what it adds to the floor's own light, and the shadow the
    ribbons cast in it. Ribbons made of cloth (Filament Body) take it too; ribbons of light keep their own."""
    light: tuple = (0., 0., 0.)         # linear rgb on the open floor; black: no key light
    direction: tuple = (0., -1., 0.)    # the way it travels (unit, always down)
    shadow: float = 0.                  # how much of it one sheet stops
    softness: float = .5                # how wide a shadow's edge gets for each unit its caster stands above the floor
    layers: float = .25                 # how much of its own shade each sheet behind the first adds (0: one shadow)
    map_size: tuple = (2048, 1024)      # the light map's texels, along the ribbons and across them

    @property
    def casts(self) -> bool:
        return self.shadow > 0. and max(self.light) > 0.


def key_light_direction(turn, height) -> tuple:
    """The way a key light travels: ``turn`` degrees round from straight toward the viewer (positive: its shadows fall
    to the right), ``height`` degrees above the floor."""
    turn, height = math.radians(float(turn)), math.radians(float(height))
    return (math.sin(turn)*math.cos(height), -math.sin(height), math.cos(turn)*math.cos(height))


@dataclass(frozen=True)
class Recipe:
    environment: Environment = field(default_factory=Environment)
    fog: Fog | None = field(default_factory=Fog)
    floor: Floor = field(default_factory=Floor)
    flow: Flow = field(default_factory=Flow)
    shaping: Shaping = field(default_factory=Shaping)
    # Each ribbon's own colours, (centre, edge) per ribbon: quiet (the ribbon's base) and loud (taken per knot by
    # the tuner's tint target). A look coloured by ribbon (bass, mid, high) rather than by the world grade sets the
    # grade's sheet share near 0.
    ribbon_colours: dict = field(default_factory=lambda: dict(low=PALETTE, high=PALETTE))
    # Mock-directed look (WR-04): saturated darker body, thin near-white irregular strands and rims, visible glints.
    material: RibbonMaterial = field(default_factory=lambda: RibbonMaterial(
        strands=40., strand_half_width=.018, strand_light=1.5, strand_white=.04, strand_jitter=.35, strand_warp=.18,
        strand_variation=.9, cross_curve=.35, warp_frequency=.2, rim_light=2.9, rim_white=.08, rim_half_width=.009,
        fill_light=.12, fill_centre=.3, rim_glow_light=.35,
        rim_glow_width=.04, body_alpha=.025, body_tint=.4, glint_density=1.4, glint_chance=.12, glint_light=3.,
        glint_radius=.25, glint_min_pixels=.8))
    sparks: RibbonSparks | None = field(default_factory=lambda: RibbonSparks(per_knot=16, lifetime=4.5, drift=1.2, rise=.4,
                                                                       smallest=1.6, largest=5., light=16., white=.25))
    strays: RibbonStrays | None = None  # free liquid strands peeling off the sheets (the alternate board)
    # World colour grade (preset look): the mock's cyan left, blue-violet middle, magenta right across the view,
    # taking this share of each ribbon's own colour so identities still read. History tint carries reactivity.
    # (left, mid, right, world x range, ribbon share, mist share): mixing a magenta sheet far toward cyan passes
    # through grey, so the sheets take a small share and keep their identities; the mist takes most of it.
    # Preset colour data: a low-reactivity and a high-reactivity colour pair (left, right across the view). The
    # middle stop is derived by hue, so cyan -> magenta passes through blue, not lavender. Reactivity blends the
    # pairs (the lab's synthetic states are react 0 and 1). Settings (WR-08) edits these as gradient nodes.
    # Nodes are (position 0..1 across grade_range, rgb): the WR-08 gradient editor's circles. Up to six positions
    # across both pairs together; reactivity blends the two gradients position by position.
    palette: dict = field(default_factory=lambda: dict(
        low=((0., (0., .85, 1.)), (.5, hue_between((0., .85, 1.), (1., .1, .85))), (1., (1., .1, .85))),
        high=((0., (0., .85, 1.)), (.5, hue_between((0., .85, 1.), (1., .1, .85))), (1., (1., .1, .85)))))
    # World x range of the pair, the sheets' share (small: identities hold), the mist's share.
    grade_range: tuple = (-6., 6.)
    grade_share: tuple = (.3, .75)
    bloom: float = .14
    exposure: float = 1.
    # Pulse Rim: the rims (crisp line and rim glow) brighten by 1 + pulse_rim x the published pulse appearance field
    # where the pulse is (light pass only). 0 draws exactly the rims without it.
    pulse_rim: float = 0.
    bead: BeadLook = field(default_factory=BeadLook)   # read only while the frame publishes beads
    key: KeyLight = field(default_factory=KeyLight)
    smoke: SmokeLook | None = None     # read only while the frame publishes smoke
    cloth: bool = False                # Filament Body above 0 at either end (as ``Floor.reflects``)


FLOOR_CONTACT = (0., .03, .15)
VIEW_SLOPE = math.tan(math.radians(-SPEC.pitch_base_degrees))
