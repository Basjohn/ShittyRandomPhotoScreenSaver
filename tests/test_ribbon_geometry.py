"""A ribbon's sample is admitted whole or refused by name."""
import math

import pytest

from core.ribbon_geometry import PathSample


@pytest.mark.parametrize('sample', [
    PathSample(0, (0, 0)), PathSample(math.inf, (0, 0, 0)), PathSample(0, (0, 0, 0), 0), PathSample(0, (1e300, 0, 0)),
    PathSample(0, (0, 0, 0), twist=math.nan), PathSample(1e300, (0, 0, 0))])
def test_an_invalid_sample_is_refused(sample):
    with pytest.raises(ValueError):
        sample.admitted()
