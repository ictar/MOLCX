import numpy as np
import pandas as pd
import pytest

from area_estimation import Z95, cluster_estimates, stratified_estimates

CLASSES = ['Deforestation', 'Forest gain', 'Stable forest', 'Stable non-forest']


@pytest.fixture
def olofsson():
    """Worked example of Olofsson et al. (2014), section 5 (Tables 8-10): 30 m pixels, areas in ha."""
    counts = pd.DataFrame([[66, 0, 5, 4], [0, 55, 8, 12], [1, 0, 153, 11], [2, 1, 9, 313]],
                          index=CLASSES, columns=CLASSES)
    area = pd.Series([200000, 150000, 3200000, 6450000], index=CLASSES) * 0.09
    return stratified_estimates(counts, area)


def test_olofsson_overall_accuracy(olofsson):
    assert olofsson['overall']['OA'] == pytest.approx(0.947, abs=5e-4)
    assert Z95 * olofsson['overall']['OA_SE'] == pytest.approx(0.018, abs=1e-3)


def test_olofsson_area_estimates(olofsson):
    c = olofsson['classes'].set_index('Class')
    # published: estimated area +- 95% CI (ha)
    expected = {'Deforestation': (21158, 6158), 'Forest gain': (11686, 3756),
                'Stable forest': (285770, 15510), 'Stable non-forest': (581386, 16281)}
    for cls, (est, ci) in expected.items():
        assert c.loc[cls, 'Area_est'] == pytest.approx(est, abs=1)
        assert Z95 * c.loc[cls, 'Area_est_SE'] == pytest.approx(ci, abs=1)
    assert c['Area_est'].sum() == pytest.approx(900000)


def test_olofsson_user_producer_accuracy(olofsson):
    c = olofsson['classes'].set_index('Class')
    assert c.loc['Deforestation', 'UA'] == pytest.approx(0.88, abs=5e-3)
    assert Z95 * c.loc['Deforestation', 'UA_SE'] == pytest.approx(0.07, abs=5e-3)
    assert c.loc['Deforestation', 'PA'] == pytest.approx(0.75, abs=5e-3)
    assert Z95 * c.loc['Deforestation', 'PA_SE'] == pytest.approx(0.21, abs=5e-3)
    assert c.loc['Forest gain', 'PA'] == pytest.approx(0.85, abs=5e-3)
    assert Z95 * c.loc['Forest gain', 'PA_SE'] == pytest.approx(0.25, abs=5e-3)


def test_area_proportions_sum_to_one(olofsson):
    cells = olofsson['cells']
    assert cells['p_ij'].sum() == pytest.approx(1)
    p = cells.pivot(index='Map_Class', columns='Reference_Class', values='p_ij')
    c = olofsson['classes'].set_index('Class')
    assert np.allclose(p.sum(axis=1).reindex(CLASSES), c['p_map'].reindex(CLASSES))
    assert np.allclose(p.sum(axis=0).reindex(CLASSES), c['p_ref'].reindex(CLASSES))


def test_census_matches_pixel_counts():
    """With a census (map area = counts), p_ij = n_ij / n and UA / PA / F1 are the pixel-count values."""
    counts = pd.DataFrame([[50, 5], [10, 35]], index=['A', 'B'], columns=['A', 'B'])
    r = stratified_estimates(counts, counts.sum(axis=1) * 0.01)
    p = r['cells'].pivot(index='Map_Class', columns='Reference_Class', values='p_ij')
    assert np.allclose(p.to_numpy(), counts.to_numpy() / 100)
    c = r['classes'].set_index('Class')
    assert c.loc['A', 'UA'] == pytest.approx(50 / 55)
    assert c.loc['A', 'PA'] == pytest.approx(50 / 60)
    assert c.loc['A', 'F1'] == pytest.approx(2 * 50 / (55 + 60))
    assert r['overall']['OA'] == pytest.approx(0.85)


def test_single_unit_stratum_gives_nan_ua():
    counts = pd.DataFrame([[1, 0], [3, 40]], index=['A', 'B'], columns=['A', 'B'])
    c = stratified_estimates(counts, pd.Series({'A': 1.0, 'B': 43.0}))['classes'].set_index('Class')
    assert np.isnan(c.loc['A', 'UA_SE'])
    assert np.isfinite(c.loc['B', 'UA_SE'])


def test_cluster_estimates_match_direct_ratio_variance():
    rng = np.random.default_rng(1)
    tiles = [pd.DataFrame(rng.integers(0, 100, (3, 3)) + np.diag(rng.integers(100, 400, 3)),
                          index=list('abc'), columns=list('abc')) * 0.09 for _ in range(6)]
    r = cluster_estimates(tiles)
    cube = np.stack([t.to_numpy() for t in tiles])
    total = cube.sum(axis=(1, 2))

    # OA: agreed area / area per tile
    y = np.trace(cube, axis1=1, axis2=2)
    oa = y.sum() / total.sum()
    var = 6 / 5 * ((y - oa * total) ** 2).sum() / total.sum() ** 2
    assert r['overall']['OA'] == pytest.approx(oa)
    assert r['overall']['OA_SE'] == pytest.approx(np.sqrt(var))

    # UA of class a: agreed a / mapped a (rows = map)
    c = r['classes'].set_index('Class')
    y, x = cube[:, 0, 0], cube[:, 0, :].sum(axis=1)
    ua = y.sum() / x.sum()
    var = 6 / 5 * ((y - ua * x) ** 2).sum() / x.sum() ** 2
    assert c.loc['a', 'UA'] == pytest.approx(ua)
    assert c.loc['a', 'UA_SE'] == pytest.approx(np.sqrt(var))
    assert c['Area_est'].sum() == pytest.approx(total.sum())
    assert r['overall']['N'] == 6


def test_cluster_single_tile_has_no_se():
    r = cluster_estimates([pd.DataFrame([[5, 1], [2, 7]], index=['A', 'B'], columns=['A', 'B'])])
    assert np.isnan(r['overall']['OA_SE'])
