"""BeliefMap: Interactive Bayesian scheduling research prototype."""

from pathlib import Path
import streamlit as st
import matplotlib.pyplot as plt
import pandas as pd

from beliefmap_sim_final import make_world, evaluate, METHODS

BASE = Path(__file__).resolve().parent

st.set_page_config(
    page_title="BeliefMap Research Prototype",
    page_icon="🌐",
    layout="wide"
)

st.title("BeliefMap")
st.subheader(
    "Bandwidth-Aware Conflict Resolution "
    "for Participatory Visual SLAM"
)

st.caption(
    "Bayesian conflict estimation and bandwidth-constrained "
    "landmark update scheduling."
)

st.sidebar.header("Simulation Controls")

seed = st.sidebar.number_input(
    "Random seed", 0, 100000, 42
)

users = st.sidebar.slider(
    "Simulated users", 2, 7, 4
)

noise = st.sidebar.slider(
    "Observation noise", 0.0, 0.40, 0.40, 0.01
)

budget = st.sidebar.slider(
    "Bandwidth budget (bytes)",
    2000, 18000, 6000, 1000
)

epoch = st.sidebar.slider(
    "Detection replay epoch", 1, 12, 12
)

@st.cache_data
def world_for(seed, users, noise):
    return make_world(
        seed=int(seed),
        users=users,
        noise=noise
    )

@st.cache_data
def comparison_for(seed, users, noise, budget):
    world = world_for(seed, users, noise)

    df = pd.DataFrame([
        evaluate(world, method, budget)
        for method in METHODS
    ])

    df["useful_per_KB"] = (
        1000 * df["useful"]
        / df["bytes_used"].replace(0, float("nan"))
    ).fillna(0)

    return df

world = world_for(seed, users, noise)
metrics = world["history"].iloc[epoch - 1]

live, experiments, methodology = st.tabs([
    "Live Simulation",
    "Experimental Results",
    "Research Methodology"
])

with live:

    a, b, c, d = st.columns(4)

    a.metric("Landmarks", len(world["belief"]))
    b.metric("Detection Precision", f"{metrics.precision:.3f}")
    c.metric("Detection Recall", f"{metrics.recall:.3f}")
    d.metric("Detection F1", f"{metrics.f1:.3f}")

    st.caption(
        "Detection metrics follow the selected replay epoch. "
        "Map and scheduling results use final-epoch observations."
    )

    left, right = st.columns(2)

    with left:

        st.subheader("Synthetic Landmark Map")

        fig, ax = plt.subplots(figsize=(7, 5))

        contested = world["belief"] < 0.45

        ax.scatter(
            world["coords"][~contested, 0],
            world["coords"][~contested, 1],
            s=20,
            alpha=0.65,
            color="#64748b",
            label="Not contested"
        )

        ax.scatter(
            world["coords"][contested, 0],
            world["coords"][contested, 1],
            s=40,
            marker="x",
            color="#dc2626",
            label="Contested"
        )

        ax.set(
            xlabel="Synthetic X",
            ylabel="Synthetic Y"
        )

        ax.legend()
        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    with right:

        st.subheader("Belief Convergence")

        fig, ax = plt.subplots(figsize=(7, 5))

        h = world["history"]

        ax.plot(
            h.epoch, h.stable_belief,
            label="Stable landmarks",
            color="#2563eb",
            linewidth=2
        )

        ax.plot(
            h.epoch, h.changed_belief,
            label="Changed landmarks",
            color="#dc2626",
            linewidth=2
        )

        ax.axhline(
            0.45,
            color="gray",
            linestyle="--",
            label="Conflict threshold"
        )

        ax.axvline(
            epoch,
            color="gray",
            linestyle=":"
        )

        ax.set(
            xlabel="Replay epoch",
            ylabel="Mean belief",
            ylim=(0, 1)
        )

        ax.legend()
        fig.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    st.subheader("Bandwidth-Aware Scheduler Comparison")

    df = comparison_for(seed, users, noise, budget)

    bayes = df[
        df.method == "BeliefMap Bayesian"
    ].iloc[0]

    smallest = df[
        df.method == "Smallest-first"
    ].iloc[0]

    a, b, c, d = st.columns(4)

    a.metric(
        "Bayesian useful updates",
        int(bayes.useful),
        delta=int(bayes.useful - smallest.useful),
        help="Difference relative to Smallest-first"
    )

    b.metric(
        "Bandwidth consumed",
        f"{int(bayes.bytes_used):,} B"
    )

    c.metric(
        "Useful updates per KB",
        f"{bayes.useful_per_KB:.3f}"
    )

    d.metric(
        "Useful-update recall",
        f"{bayes.useful_recall:.1%}"
    )

    if (df.bytes_used <= budget).all():
        st.success("All schedulers respect the bandwidth budget.")
    else:
        st.error("Bandwidth constraint violation detected.")

    st.dataframe(
        df[[
            "method",
            "selected",
            "useful",
            "bytes_used",
            "useful_recall",
            "useful_per_KB"
        ]].round(4),
        hide_index=True,
        use_container_width=True
    )

    left, right = st.columns(2)

    with left:
        st.subheader("Useful Updates Delivered")
        st.bar_chart(df.set_index("method")["useful"])

    with right:
        st.subheader("Useful Updates per KB")
        st.bar_chart(df.set_index("method")["useful_per_KB"])

    st.download_button(
        "Download simulation results",
        df.to_csv(index=False),
        file_name="beliefmap_live_results.csv",
        mime="text/csv"
    )

with experiments:

    st.header("Reproducible Experimental Results")

    scenarios = {
        "Low noise (0.08) — Seeds 42–51":
            "results_v3_low_noise",

        "High noise (0.40) — Seeds 42–51":
            "results_v3_high_noise",

        "Independent validation — Seeds 200–209":
            "results_v3_validation_high"
    }

    scenario = st.selectbox(
        "Experimental scenario",
        list(scenarios)
    )

    path = BASE / scenarios[scenario]

    summary_path = path / "scheduler_summary.csv"
    raw_path = path / "scheduler_results.csv"

    if summary_path.exists() and raw_path.exists():

        summary = pd.read_csv(summary_path)
        raw = pd.read_csv(raw_path)

        selected = st.multiselect(
            "Algorithms to compare",
            METHODS,
            default=[
                "BeliefMap Bayesian",
                "BeliefMap optimized",
                "BeliefMap greedy",
                "Smallest-first"
            ]
        )

        filtered = summary[
            summary.method.isin(selected)
        ]

        st.subheader("Useful Updates vs Bandwidth")

        if selected:

            fig, ax = plt.subplots(figsize=(10, 5))

            for method in selected:

                g = filtered[
                    filtered.method == method
                ].sort_values("budget")

                ax.plot(
                    g.budget,
                    g.useful_mean,
                    marker="o",
                    linewidth=2,
                    label=method
                )

            ax.set(
                xlabel="Bandwidth budget (bytes)",
                ylabel="Mean useful updates"
            )

            ax.grid(alpha=0.2)
            ax.legend()
            fig.tight_layout()
            st.pyplot(fig)
            plt.close(fig)

        else:
            st.info("Select at least one algorithm.")

        st.subheader("Experimental Summary")

        st.dataframe(
            filtered.round(4),
            hide_index=True,
            use_container_width=True
        )

        st.caption(
            f"{len(raw)} experimental records. "
            f"{raw.seed.nunique()} random seeds."
        )

        violations = int(
            (raw.bytes_used > raw.budget).sum()
        )

        st.metric("Bandwidth violations", violations)

        st.download_button(
            "Download complete experimental data",
            raw.to_csv(index=False),
            file_name="beliefmap_experimental_results.csv",
            mime="text/csv"
        )

    else:
        st.warning("Experimental result files were not found.")

with methodology:

    st.header("Research Methodology")

    st.markdown("""
    ### 1. Conflict Detection

    Each landmark maintains a Beta belief model.
    Quality-weighted observations update the belief
    over 12 replay epochs.

    Landmarks with belief below 0.45 are considered
    contested candidates.

    ### 2. Bayesian Conflict Estimation

    The final scheduler estimates the probability
    of genuine change using observed conflict counts,
    a prior conflict probability of 0.20, and an
    assumed observation-noise model.

    ### 3. Bandwidth-Constrained Scheduling
    """)

    st.latex(
        r"\max \sum_{i=1}^{n} P_i x_i"
    )

    st.latex(
        r"\sum_{i=1}^{n} c_i x_i \leq B"
    )

    st.markdown("""
    - P: Estimated genuine conflict probability.
    - x: Binary update-selection decision.
    - c: Transmission cost.
    - B: Available bandwidth budget.

    ### 4. Evaluation

    The simulator compares eight scheduling methods
    across six bandwidth budgets.

    Ground-truth labels are used only for evaluation,
    not for scheduling decisions.

    ### 5. Limitations

    - Synthetic landmark observations and update costs.
    - No direct integration with ORB-SLAM3.
    - Known noise model and assumed conflict prior.
    - No measured real-world localization improvement.
    - Higher useful-update delivery does not necessarily
      imply higher efficiency per consumed byte.
    """)

st.divider()

st.caption(
    "BeliefMap | CS 692 Final Research Project | "
    "George Mason University"
)
