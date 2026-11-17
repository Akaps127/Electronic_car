import warnings

import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="module")
def pool():
    from battery_triage.m9_twin.pool import build_pool

    oof = pd.read_parquet("data/derived/m2_oof_predictions.parquet")
    return build_pool(oof, n=200, seed=0, K=200)


def test_refused_pack_transport_is_deducted_from_network_net(pool):
    from battery_triage.m9_twin.network_twin import NetConfig, NetTwin, summarize

    tw = NetTwin(
        NetConfig(
            policy="P0", routing="R1", start="2030-01-01", days=45,
            volume=0.05, centers=["KECO_SH"], storage={"KECO_SH": 0},
        ),
        pool, seed=17, rep=0,
    ).run()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        total, _ = summarize(tw)

    assert tw.refused
    # Every overflow is evaluated externally before it enters internal queues;
    # there is no corresponding internal result or second sale value.
    assert not tw.rec and not tw.unlab
    assert all(not c.wait and not c.qF and not c.qM for c in tw.C)
    assert tw.n == 0
    refused_margin = sum(record[2] for record in tw.refused)
    refused_transport = sum(record[3] for record in tw.refused)
    first_tier_cost = sum(sum(costs.values()) for costs in tw.cost_by_year.values())
    assert all(not key.startswith("inspection_")
               for costs in tw.cost_by_year.values() for key in costs)
    assert refused_transport > 0
    assert np.isnan(total["days_to_label"])
    assert not any("Mean of empty slice" in str(w.message) for w in caught)
    assert total["net_per_day"] == pytest.approx(
        (refused_margin - refused_transport - first_tier_cost) / 45
    )
