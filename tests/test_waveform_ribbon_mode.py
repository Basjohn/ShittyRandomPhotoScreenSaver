"""Production-shaped waveform configuration, ownership and native preparation gates."""
from core.settings.default_contract import require_canonical_default
from core.settings.visualizer_mode_settings import require_mode_settings
from core.waveform_ribbon_dynamics import WaveformDynamics
from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings
from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime


def parameters():
    return {control.key:require_canonical_default('widgets.spotify_visualizer.'+control.key)
            for control in require_mode_settings('waveform_ribbon').controls}


def test_nested_configuration_edits_invalidate_the_compiled_consumer():
    values=parameters();runtime=WaveformRibbonFrameRuntime()
    first=runtime.configure(values)
    assert runtime.configure(values) is first
    values['waveform_ribbon_routing']['height'][0][0]=.4
    second=runtime.configure(values)
    assert second is not first and second.controls.routing['height'][0][0]==.4
    values['waveform_ribbon_ribbons'][0]['quiet'][0][0]=.42
    third=runtime.configure(values)
    assert third is not second and third.controls.cards[0]['quiet'][0][0]==.42
    runtime.retire()
    assert runtime.configure(values) is None


def test_floor_and_mist_ranges_follow_passage_independently_of_light_routing():
    values=parameters()
    values['waveform_ribbon_mist_enabled']=True  # Explicitly exercise the optional retained volume.
    values['waveform_ribbon_routing']['light']=[[0.,1.] for _ in range(6)]
    values['waveform_ribbon_floor_brightness']=[.2,2.]
    values['waveform_ribbon_fog_density']=[.01,.1]
    config=CompiledWaveformSettings(values);model=WaveformDynamics(config.controls)
    while not model.ready:model.advance(1/90,bands=(0.,0.,0.),intensity=0.,presence=0.)  # primed, no more
    quiet=config.scene(model.snapshot())
    for _ in range(90):snapshot=model.advance(1/90,bands=(.8,.7,.6),intensity=.9,presence=1.)
    hot=config.scene(snapshot)
    assert dict(snapshot.drives)['light']==0.
    assert hot.floor.albedo_gain>quiet.floor.albedo_gain+1.
    assert hot.fog.density>quiet.fog.density+.04


