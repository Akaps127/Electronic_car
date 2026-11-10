from battery_triage.m1_features.load import load_processed, U_COLS

EXPECTED = {"NMC_2.1Ah": 67, "LMO_10Ah": 95, "NMC_21Ah": 52, "LFP_35Ah": 56, "LMO_25Ah": 96, "LMO_26Ah": 98}


def test_load_shapes():
    df = load_processed("data/raw/pulsebat_processed")
    counts = df.groupby("dataset")["battery_id"].nunique().to_dict()
    assert counts == EXPECTED                       # 464 batteries, upstream README table
    assert len(df) <= 464 * 10                      # LMO 25Ah misses some SOC rows (948/96)
    assert df.groupby("battery_id")["SOH"].nunique().max() == 1
    assert not df[U_COLS + ["SOH", "SOC"]].isna().any().any()
    assert df.loc[df.dataset == "NMC_2.1Ah", "group_id"].nunique() == 12
    assert set(df.SOC.unique()) <= {5, 10, 15, 20, 25, 30, 35, 40, 45, 50}
    assert df.loc[~df.field_retired, "dataset"].unique().tolist() == ["NMC_2.1Ah"]
    assert 0.42 < df.SOH.min() < 0.43 and 1.02 < df.SOH.max() < 1.03   # data/README: 0.426~1.029
