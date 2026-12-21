import pandas as pd, glob, sys

sys.path.insert(0, "src")
import forecast_lib as f

s = (
    pd.concat(pd.read_csv(p) for p in glob.glob("data/sales/*"))
    .dropna(subset=["store_id"])
    .query("units_sold>=0")
)
x = f.add_features(
    f.build_panel(
        s,
        *(
            pd.read_csv(f"data/{n}/{n}.csv")
            for n in ["stores", "products", "promotions"]
        ),
    )
)
tr, te, c = f.split_backtest(x)
pred = f.train_model(tr).predict(f.model_input(te))
lo, hi = f.predict_bounds(f.train_bounds(tr), te, pred)
print(len(te), te.units_sold.between(lo, hi).mean(), f.wape(te.units_sold, pred))
