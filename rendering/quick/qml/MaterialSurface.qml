import QtQuick
import "SurfaceContrast.js" as SurfaceContrast

// One card's surface material (Docs/Architecture/Card_Surface_Materials.md). It samples
// the display's one shared NativeSurfaceBackdropSource through this card's rounded shape and
// draws nothing else: no capture, blur pass, layer or timer of its own. Loaded only
// while the card's material is not Normal; until the backdrop's first refresh (texture
// alpha 0) it paints exactly the Normal fill.
ShaderEffect {
    id: surface
    objectName: "materialSurface"

    property var backdrop: null
    property string material: "acrylic"
    property real opacityAdjust: 0.0
    property real cornerRadius: 8.0
    // Top left, top right, bottom right, bottom left; every corner takes cornerRadius unless a card says otherwise.
    property vector4d cornerRadii: Qt.vector4d(cornerRadius, cornerRadius, cornerRadius, cornerRadius)
    property real contentInset: 8.0
    property real borderWidth: 0.0
    // ShaderEffect float uniforms: keep the QML property types identical to GLSL.
    property real fillSurfaceEnabled: 1.0
    property real borderSurfaceEnabled: 0.0
    property string borderMaterial: "normal"
    property real borderOpacityAdjust: 0.0
    property color borderNormalColor: "#e6ffffff"
    property color borderTintColor: "#e6ffffff"
    property color normalColor: "#b3101010"
    property color tintColor: "#b3101010"
    property color textColor: "#ffffffff"
    property color legibilityInk: Qt.rgba(textColor.r, textColor.g, textColor.b, textColor.a * 0.55)

    // One concentric panel carries the card's steady ink. The required reference
    // ratio is derived from that ink's actual colour/effective alpha at style edges;
    // the shader separately composes material density and enforces the linear-light
    // ink floor. No per-line rows or per-run plates sit on the card itself.
    readonly property real panelContrastFloor: SurfaceContrast.requiredReferenceContrast(textColor, legibilityInk)
    readonly property var contrastLimits: SurfaceContrast.limits(textColor, panelContrastFloor)
    readonly property vector4d panelLimits: Qt.vector4d(contrastLimits[0], contrastLimits[1],
                                                       contrastLimits[2], contrastLimits[3])
    // A child control without text (Media's volume track) passes false: no darker panel, no
    // floor, so its material and backdrop read through.
    property bool legibilityPanel: true

    // Presentation constants per material (one shader, different uniforms):
    //   blurTint        = (blur level 0 light .. 1 heavy, tint opacity at theme alpha 0, at 1, saturation)
    //   lightNoise      = (luminosity pull toward the tint, grain, haze toward white, smoke darkening)
    //   glassLegibility = (edge highlight, refraction px, panel density relief, ink contrast floor)
    readonly property var parameters: ({
        "acrylic": [Qt.vector4d(1.0, legibilityPanel ? 0.294 : 0.336, legibilityPanel ? 0.49 : 0.56, 1.35), Qt.vector4d(legibilityPanel ? 0.21 : 0.24, 0.030, 0.0, 0.0),
                    Qt.vector4d(0.0, 0.0, 0.30, surface.panelContrastFloor)],
        "glass": [Qt.vector4d(0.0, 0.05, 0.28, 1.15), Qt.vector4d(0.0, 0.0, 0.0, 0.0),
                  Qt.vector4d(0.20, legibilityPanel ? 4.5 : 5.0, 0.20, surface.panelContrastFloor)],
        "frosted": [Qt.vector4d(1.0, legibilityPanel ? 0.16 : 0.20, legibilityPanel ? 0.336 : 0.42, 0.80), Qt.vector4d(0.0, 0.045, legibilityPanel ? 0.176 : 0.22, 0.0),
                    Qt.vector4d(0.05, 0.0, 0.20, surface.panelContrastFloor)],
        "mica": [Qt.vector4d(1.0, legibilityPanel ? 0.504 : 0.576, legibilityPanel ? 0.602 : 0.688, 0.70), Qt.vector4d(legibilityPanel ? 0.315 : 0.36, 0.0, 0.0, 0.0),
                 Qt.vector4d(0.0, 0.0, 0.30, surface.panelContrastFloor)],
        "smoked": [Qt.vector4d(0.45, legibilityPanel ? 0.245 : 0.28, legibilityPanel ? 0.406 : 0.464, 0.55), Qt.vector4d(0.0, 0.012, 0.0, legibilityPanel ? 0.315 : 0.36),
                   Qt.vector4d(0.06, 0.0, 0.30, surface.panelContrastFloor)]
    })
    // Border and fill use the same ShaderEffect quad and backdrop sampler.
    // Border coefficients always use the no-legibility variant: a narrow stroke
    // must never inherit the card's text contrast floor or darkened panel.
    readonly property var borderParameters: ({
        "acrylic": [Qt.vector4d(1.0, 0.336, 0.56, 1.35), Qt.vector4d(0.24, 0.030, 0.0, 0.0), Qt.vector4d(0.0, 0.0, 0.0, 1.0)],
        "glass": [Qt.vector4d(0.0, 0.05, 0.28, 1.15), Qt.vector4d(0.0, 0.0, 0.0, 0.0), Qt.vector4d(0.20, 5.0, 0.0, 1.0)],
        "frosted": [Qt.vector4d(1.0, 0.20, 0.42, 0.80), Qt.vector4d(0.0, 0.045, 0.22, 0.0), Qt.vector4d(0.05, 0.0, 0.0, 1.0)],
        "mica": [Qt.vector4d(1.0, 0.576, 0.688, 0.70), Qt.vector4d(0.36, 0.0, 0.0, 0.0), Qt.vector4d(0.0, 0.0, 0.0, 1.0)],
        "smoked": [Qt.vector4d(0.45, 0.28, 0.464, 0.55), Qt.vector4d(0.0, 0.012, 0.0, 0.36), Qt.vector4d(0.06, 0.0, 0.0, 1.0)]
    })
    readonly property var resolvedBorderParameters: borderParameters[borderMaterial] || borderParameters["acrylic"]
    readonly property vector4d borderBlurTint: resolvedBorderParameters[0]
    readonly property vector4d borderLightNoise: resolvedBorderParameters[1]
    readonly property vector4d borderGlassLegibility: resolvedBorderParameters[2]

    readonly property var resolvedParameters: parameters[material] || parameters["acrylic"]

    // Dark ink (light themes): the panel's furthest lift toward its anchor, the card's
    // Settings-variant shell density (never less than the reference ink needs over black).
    // Every theme: the composed panel over a black and a white backdrop, against which each
    // text run corrects its own ink (OverlayCard.surfaceInkSolution). Style edges only.
    readonly property real panelCeiling: SurfaceContrast.panelCeiling(material, resolvedParameters,
                                                                      tintColor, contrastLimits, opacityAdjust)
    readonly property var inkPoles: SurfaceContrast.inkPoles(resolvedParameters, tintColor, contrastLimits,
                                                            panelCeiling, opacityAdjust)
    // underlay: the fill the run sits on inside the card (transparent: the panel itself).
    function legibleInk(color, opacity, small, underlay) {
        return SurfaceContrast.legibleInk(color, opacity, inkPoles, small, panelLimits.y > 0.5, underlay)
    }

    // Shader inputs (names match surface_material.frag's uniform block).
    readonly property var source: backdrop
    readonly property vector2d itemSize: Qt.vector2d(width, height)
    readonly property vector4d blurTint: resolvedParameters[0]
    readonly property vector4d lightNoise: resolvedParameters[1]
    readonly property vector4d glassLegibility: legibilityPanel ? resolvedParameters[2]
        : Qt.vector4d(resolvedParameters[2].x, resolvedParameters[2].y, 0.0, 1.0)
    // The conventions include's values for the target this card draws into (N1.4's gl_FragCoord rule): the grain
    // reads the fragment's pixel in OpenGL's row convention, so a backend whose rows run top-down flips the row
    // against the target's height in pixels (the window's size at its own device pixel ratio, not the screen's).
    // Until the scene graph names its backend (Unknown) nothing flips.
    readonly property bool targetRowsTopDown: GraphicsInfo.api === GraphicsInfo.Vulkan
        || GraphicsInfo.api === GraphicsInfo.Direct3D11 || GraphicsInfo.api === GraphicsInfo.Direct3D12
        || GraphicsInfo.api === GraphicsInfo.Metal
    readonly property vector4d srpssConventions: Qt.vector4d(targetRowsTopDown ? 1.0 : 0.0, 0.0, 0.0, 0.0)
    // The render target's ratio: a hidden host's window reports its target's, a shown window its screen's.
    readonly property real targetPixelRatio: Window.window
        ? Window.window.devicePixelRatio : 1.0
    readonly property vector2d targetPx: Qt.vector2d(Math.round(Window.width * targetPixelRatio),
                                                     Math.round(Window.height * targetPixelRatio))
    // The shader snaps a card's border to whole device pixels (floor(w * ratio + 0.5) / ratio, the rule Qt applies to a
    // Rectangle border and the Visualizer's content clip applies to its inset), so every MaterialSurface border meets
    // the content it frames with no overlap and no seam. Guarded: a ratio of 0 would divide by zero.
    readonly property real borderPixelRatio: Math.max(0.01, targetPixelRatio)
    // 0 on the surface itself; its opaque cover below sets 1 (the shader's discard of every pixel not fully covered).
    readonly property real opaqueOnly: 0.0

    // The opaque cover (Current_Plan.md 8.0 round 2 (b)): every frame Qt Quick redraws the whole window, so a face
    // over the wallpaper and the dimming cost three full-area layers (the wallpaper, the dimming, this blended face),
    // although where the face's alpha is 1 only its own colour survives. The cover is this quad again, with the same
    // uniforms, unblended, so Qt draws it in its opaque pass, front to back, before everything beneath: it keeps exactly
    // the pixels of alpha 1 (source-over leaves the source there) and discards the rest (the rounded corners, the
    // anti-aliased edge, a fade below full opacity, the Normal fill before the backdrop's first build), which this
    // surface draws as before. The depth it writes rejects what lies beneath its pixels. Pixel-identical by
    // construction. Only a filled face: the border-only form's interior is transparent (and returns before the cover's
    // discard).
    ShaderEffect {
        id: opaqueCover
        objectName: "materialSurfaceCover"
        anchors.fill: parent
        visible: surface.fillSurfaceEnabled > 0.5
        blending: false
        readonly property var source: surface.source
        readonly property vector2d itemSize: surface.itemSize
        readonly property vector4d cornerRadii: surface.cornerRadii
        readonly property real contentInset: surface.contentInset
        readonly property real borderWidth: surface.borderWidth
        readonly property real opacityAdjust: surface.opacityAdjust
        readonly property color normalColor: surface.normalColor
        readonly property color tintColor: surface.tintColor
        readonly property color textColor: surface.textColor
        readonly property vector4d blurTint: surface.blurTint
        readonly property vector4d lightNoise: surface.lightNoise
        readonly property vector4d glassLegibility: surface.glassLegibility
        readonly property vector4d panelLimits: surface.panelLimits
        readonly property real panelCeiling: surface.panelCeiling
        readonly property real fillSurfaceEnabled: surface.fillSurfaceEnabled
        readonly property real borderSurfaceEnabled: surface.borderSurfaceEnabled
        readonly property real borderOpacityAdjust: surface.borderOpacityAdjust
        readonly property color borderNormalColor: surface.borderNormalColor
        readonly property color borderTintColor: surface.borderTintColor
        readonly property vector4d borderBlurTint: surface.borderBlurTint
        readonly property vector4d borderLightNoise: surface.borderLightNoise
        readonly property vector4d borderGlassLegibility: surface.borderGlassLegibility
        readonly property vector4d srpssConventions: surface.srpssConventions
        readonly property vector2d targetPx: surface.targetPx
        readonly property real borderPixelRatio: surface.borderPixelRatio
        readonly property real opaqueOnly: 1.0
        vertexShader: surface.vertexShader
        fragmentShader: surface.fragmentShader
    }

    blending: true
    vertexShader: "shaders/surface_material.vert.qsb"
    fragmentShader: "shaders/surface_material.frag.qsb"
}
