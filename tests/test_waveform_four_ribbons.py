"""Forward-only three-card migration and actual four-card logical/renderer admission."""
from dataclasses import replace
import copy
import numpy as np
from core.waveform_ribbon_authoring import admit_ribbons,RIBBON_CAPACITY
from core.waveform_ribbon_dynamics import WaveformDynamics
from tests.test_waveform_ribbon_mode import parameters
from widgets.spotify_visualizer.waveform_ribbon_parameters import CompiledWaveformSettings


def test_three_card_state_migrates_once_preserving_identity_values_and_visible_count():
    values=parameters();original=copy.deepcopy(values['waveform_ribbon_ribbons'][:3])
    values['waveform_ribbon_ribbons']=original;values['waveform_ribbon_count']=3
    migrated=admit_ribbons(original)
    assert migrated[:3]==original and len(migrated)==RIBBON_CAPACITY==4
    assert admit_ribbons(migrated)==migrated
    config=CompiledWaveformSettings(values)
    assert config.controls.count==3 and len(config.controls.cards)==4
    model=WaveformDynamics(config.controls)
    while not model.ready:snapshot=model.advance(1/90,bands=(0.,0.,0.),intensity=0.,presence=0.)  # primed, no more
    paths=np.frombuffer(snapshot.packet.payload,np.float32).reshape(4,-1,4)
    assert (paths[:3,2,3]>0).all() and paths[3,2,3]==0.
    for _ in range(180):snapshot=model.advance(1/90,bands=(.8,.7,.6),intensity=.9,presence=1.,
                                              controls=replace(config.controls,count=4))
    paths=np.frombuffer(snapshot.packet.payload,np.float32).reshape(4,-1,4)
    assert (paths[:,2,3]>.98).all() and snapshot.packet.instances==4
    assert np.ptp(paths[3,4::5,1])>.2


