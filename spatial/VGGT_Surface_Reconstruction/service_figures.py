"""Service, network, CPU, and fixed-state path-intervention figures."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.lines import Line2D

from figure_data import DataValidationError, FigureDataset, expect_rows
from figure_style import (
    BLUE, GRAY, GREEN, INK, LIGHT, MODEL_IDS, MODEL_NAMES, ORANGE, PURPLE,
    clean_axes, configure_plot_style,
    plt, save_figure,
)

def plot_service_baseline(dataset: FigureDataset, output_dir: Path) -> dict[str, Any]:
    """Render the four-scene reference service costs with separately recorded endpoints."""
    configure_plot_style('service')
    metric_columns = [
        'controller.selection_encoding_package',
        'controller.http_upload_to_verified_ack',
        'controller.native_request',
        'service_ready_seconds',
    ]
    baseline_table = (
        dataset.table('baseline_values.csv')
        .set_index('model_id')
        .loc[MODEL_IDS]
        .reset_index()
    )
    expect_rows(baseline_table, 6, 'Reference system means')
    (figure, axis) = plt.subplots(figsize=(7.16, 2.7))
    figure.subplots_adjust(left=0.165, right=0.98, bottom=0.19, top=0.83)
    model_positions = np.arange(6)
    offsets = [-0.26, -0.085, 0.09]
    for (column, color, label, offset) in zip(
        metric_columns[:3],
        [GRAY, BLUE, GREEN],
        ['Sender preparation', 'Upload to verified ACK', 'Native request'],
        offsets,
    ):
        axis.barh(
            model_positions + offset,
            baseline_table[column],
            height=0.145,
            color=color,
            label=label,
            zorder=2,
        )
    axis.scatter(
        baseline_table[metric_columns[3]],
        model_positions + 0.27,
        marker='D',
        s=20,
        color=INK,
        label='Measured prepare-to-ready',
        zorder=3,
    )
    for (model_index, row) in baseline_table.iterrows():
        axis.text(
            row[metric_columns[3]] + 0.45,
            model_index + 0.27,
            f'{row[metric_columns[3]]:.2f}',
            va='center',
            fontsize=7.5,
        )
    axis.set_yticks(model_positions, MODEL_NAMES)
    axis.set_ylim(5.55, -0.55)
    axis.set_xlim(0, 39)
    axis.set_xticks([0, 5, 10, 15, 20, 25, 30, 35])
    axis.set_xlabel('Elapsed time (s)')
    clean_axes(axis)
    axis.spines['left'].set_visible(False)
    axis.tick_params(axis='y', length=0)
    (handles, labels) = axis.get_legend_handles_labels()
    figure.legend(
        handles,
        labels,
        loc='upper center',
        bbox_to_anchor=(0.55, 1.0),
        ncol=2,
        frameon=False,
        fontsize=8,
    )
    return save_figure(figure, 'fig1_service_baseline', output_dir, white_background=True)


def plot_network_effects(dataset: FigureDataset, output_dir: Path) -> dict[str, Any]:
    """Render scene-equal network effects while retaining the technical-pair denominators."""
    configure_plot_style('service')
    metric_columns = ['delta_upload_to_ack_seconds', 'delta_prepare_to_ready_seconds']
    network_table = dataset.table('network_scene_values.csv')
    network_profiles = [
        ('rtt100_clean', 'RTT 100 ms, clean'),
        ('rtt50_iid1', 'RTT 50 ms, IID loss'),
        ('rtt50_burst1', 'RTT 50 ms, burst loss'),
    ]
    (figure, axes) = plt.subplots(1, 3, figsize=(7.16, 2.95), sharey=True)
    figure.subplots_adjust(left=0.165, right=0.985, bottom=0.18, top=0.78, wspace=0.13)
    pair_counts = dataset.network_pair_counts
    for (axis, (profile, profile_title)) in zip(axes, network_profiles):
        if pair_counts[profile]['pairs'] != 48:
            raise DataValidationError(f'{profile} requires 48 technical pairs')
        for (model_index, model_id) in enumerate(MODEL_IDS):
            scene_rows = network_table[
            (network_table.model == model_id) & (network_table.profile == profile)
        ]
            expect_rows(scene_rows, 4, f'{model_id}/{profile} scene means')
            for (column, color, marker, offset) in [
                (metric_columns[0], BLUE, 'o', -0.13),
                (metric_columns[1], ORANGE, 'D', 0.13),
            ]:
                scene_values = scene_rows[column].to_numpy()
                axis.plot(
                    [scene_values.min(), scene_values.max()],
                    [model_index + offset] * 2,
                    color=color,
                    lw=0.9,
                    alpha=0.6,
                )
                axis.scatter(
                    scene_values,
                    np.repeat(model_index + offset, 4),
                    s=11,
                    color=color,
                    alpha=0.35,
                    zorder=3,
                )
                axis.scatter(
                    scene_values.mean(),
                    model_index + offset,
                    s=23,
                    color=color,
                    marker=marker,
                    zorder=4,
                )
        axis.axvline(0, color='#6E767D', lw=0.8)
        axis.set_xlim(-6, 22)
        axis.set_xticks([0, 10, 20])
        axis.set_yticks(np.arange(6), MODEL_NAMES)
        axis.set_ylim(5.5, -0.5)
        axis.set_title(profile_title, pad=19)
        axis.text(
            0.5,
            1.03,
            (f"Slower pairs: upload {pair_counts[profile]['upload_slower']}/48; "
             f"ready {pair_counts[profile]['ready_slower']}/48"),
            transform=axis.transAxes,
            ha='center',
            fontsize=6.3,
        )
        axis.set_xlabel('Change from clean RTT 50 ms (s)', fontsize=7)
        clean_axes(axis)
        axis.spines['left'].set_visible(False)
        axis.tick_params(axis='y', length=0)
    figure.legend(
        handles=[
            Line2D([], [], color=BLUE, marker='o', linestyle='', label='Upload to verified ACK'),
            Line2D(
                [],
                [],
                color=ORANGE,
                marker='D',
                linestyle='',
                label='Preparation to server ready',
            ),
        ],
        loc='upper center',
        bbox_to_anchor=(0.56, 1.0),
        frameon=False,
        ncol=2,
        fontsize=8,
    )
    return save_figure(figure, 'fig2_network_effects', output_dir, white_background=True)


def plot_cpu_effects(dataset: FigureDataset, output_dir: Path) -> dict[str, Any]:
    """Compare uninstrumented service delay and separately profiled attention activity."""
    configure_plot_style('service')
    cpu_table = dataset.table('cpu_values.csv')
    expect_rows(cpu_table, 12, 'System-by-scene CPU blocks')
    # CPU delays and GPU activity are separate observations with different units.
    cohort_blocks = cpu_table.set_index(["model_id", "stratum"])
    (figure, axes) = plt.subplots(
        1,
        2,
        figsize=(7.16, 2.85),
        sharey=True,
        gridspec_kw={'width_ratios': [1.1, 1]},
    )
    figure.subplots_adjust(left=0.165, right=0.98, bottom=0.2, top=0.78, wspace=0.25)
    (service_axis, activity_axis) = axes
    for (model_index, model_id) in enumerate(MODEL_IDS):
        for (stratum, color, marker, offset) in [
            ('indoor', BLUE, 'o', -0.13),
            ('outdoor', PURPLE, 'D', 0.13),
        ]:
            row = cohort_blocks.loc[(model_id, stratum)]
            if row['status'] != 'paired_synthesis_complete':
                service_axis.text(
                    1.22,
                    model_index + offset,
                    'excluded',
                    va='center',
                    fontsize=6.6,
                    color=GRAY,
                )
                activity_axis.text(
                    -6.7,
                    model_index + offset,
                    'excluded',
                    va='center',
                    fontsize=6.6,
                    color=GRAY,
                )
                continue
            service_axis.plot(
                [row.ready_min_s, row.ready_max_s],
                [model_index + offset] * 2,
                color=color,
                lw=1.3,
            )
            service_axis.scatter(
                row.ready_mean_s, model_index + offset,
                s=24, color=color, marker=marker, zorder=4,
            )
            activity_axis.scatter(
                row.attention_mean_ms, model_index + offset,
                s=24, color=color, marker=marker, zorder=4,
            )
    service_axis.set_xscale('log', base=2)
    service_axis.set_xlim(1.1, 76)
    service_axis.set_xticks([2, 4, 8, 16, 32, 64], ['2', '4', '8', '16', '32', '64'])
    service_axis.set_xlabel('Change in dispatch-to-ready (s, log scale)', fontsize=7.5)
    service_axis.set_title('(a) Uninstrumented service delay', loc='left', pad=10)
    activity_axis.set_xlim(-7, 5)
    activity_axis.set_xticks([-6, -3, 0, 3])
    activity_axis.axvline(0, color=GRAY, lw=0.8)
    activity_axis.set_xlabel('Change in physical GPU activity (ms)', fontsize=7.5)
    activity_axis.set_title('(b) Profiled attention core', loc='left', pad=10)
    for axis in axes:
        axis.set_yticks(np.arange(6), MODEL_NAMES)
        axis.set_ylim(5.5, -0.5)
        clean_axes(axis)
        axis.spines['left'].set_visible(False)
        axis.tick_params(axis='y', length=0)
    figure.legend(
        handles=[
            Line2D([], [], color=BLUE, marker='o', linestyle='', label='Indoor scene'),
            Line2D([], [], color=PURPLE, marker='D', linestyle='', label='Outdoor scene'),
        ],
        loc='upper center',
        bbox_to_anchor=(0.56, 1.0),
        frameon=False,
        ncol=2,
        fontsize=8,
    )
    return save_figure(figure, 'fig3_cpu_attribution', output_dir, white_background=True)


def plot_worldmirror_interaction(dataset: FigureDataset, output_dir: Path) -> dict[str, Any]:
    """Render the fixed-state path-by-CPU replay experiment for four independent scenes."""
    configure_plot_style('service')
    scene_table = dataset.table('wm_values.csv').sort_values('scene_label')
    correct_endpoint = (scene_table.metric == 'builder_to_replay_ready_seconds').all()
    if len(scene_table) != 4 or not correct_endpoint:
        raise DataValidationError('The selected cohort does not satisfy the figure data contract.')
    (figure, (path_axis, interaction_axis)) = plt.subplots(
        1,
        2,
        figsize=(7.16, 2.7),
        gridspec_kw={'width_ratios': [1, 1.1]},
    )
    figure.subplots_adjust(left=0.09, right=0.985, bottom=0.2, top=0.81, wspace=0.37)
    for (condition_columns, color, marker, label) in [
        (['native_solo', 'native_cpu_load'], ORANGE, 'o', 'Native row-wise path'),
        (['direct_solo', 'direct_cpu_load'], BLUE, 's', 'Direct field arrays'),
    ]:
        for (_, row) in scene_table.iterrows():
            path_axis.plot(
                [0, 1],
                [row[column] for column in condition_columns],
                color=color,
                alpha=0.23,
                lw=0.8,
            )
        condition_means = scene_table[condition_columns].mean().values
        path_axis.plot(
            [0, 1],
            condition_means,
            color=color,
            marker=marker,
            lw=1.8,
            ms=5,
            label=label,
            zorder=3,
        )
        for (condition_index, duration) in enumerate(condition_means):
            path_axis.annotate(
                f'{duration:.3f}',
                (condition_index, duration),
                xytext=(6, 12 if condition_index == 0 and color == ORANGE else 4),
                textcoords='offset points',
                fontsize=7.5,
                color=color,
                bbox={'facecolor': 'white', 'edgecolor': 'none', 'alpha': 0.8, 'pad': 0.4},
            )
    path_axis.set_xlim(-0.15, 1.35)
    path_axis.set_xticks([0, 1], ['Solo CPU', 'CPU contention'])
    path_axis.set_ylim(0, 25)
    path_axis.set_yticks([0, 5, 10, 15, 20])
    path_axis.set_ylabel('Builder to replay first-frame save (s)', fontsize=7.5)
    path_axis.set_title('(a) Same state and exact output', loc='left', pad=9)
    clean_axes(path_axis, 'y')
    mean_interaction = scene_table.difference_in_differences.mean()
    interaction_axis.axvline(
        mean_interaction,
        color=GREEN,
        lw=1,
        ls='--',
        label=f'Scene-equal mean {mean_interaction:.3f} s',
    )
    for (scene_index, (_, row)) in enumerate(scene_table.iterrows()):
        interaction_axis.plot(
            [row.did_block_minimum, row.did_block_maximum],
            [scene_index, scene_index],
            color=GRAY,
            lw=1,
        )
        interaction_axis.scatter(
            row.difference_in_differences,
            scene_index,
            color=GREEN,
            s=30,
            zorder=3,
        )
        interaction_axis.text(
            row.difference_in_differences + 0.15,
            scene_index,
            f'{row.difference_in_differences:.2f}',
            va='center',
            fontsize=7.5,
            bbox={'facecolor': 'white', 'edgecolor': 'none', 'alpha': 0.85, 'pad': 0.3},
        )
    interaction_axis.set_yticks(
        range(4),
        [f'{row.scene_label} ({row.stratum})' for (_, row) in scene_table.iterrows()],
    )
    interaction_axis.set_ylim(3.9, -0.5)
    interaction_axis.set_xlim(0, 11.4)
    interaction_axis.set_xticks([0, 4, 8, 12])
    # Tick placement can expand limits; restore the report's 11.4-second bound.
    interaction_axis.set_xlim(0, 11.4)
    interaction_axis.set_xlabel('Reduction in CPU penalty (s)', fontsize=7.5)
    interaction_axis.set_title('(b) Path-by-CPU interaction', loc='left', pad=9)
    clean_axes(interaction_axis)
    interaction_axis.legend(loc='lower left', fontsize=7, frameon=False)
    figure.legend(
        *path_axis.get_legend_handles_labels(),
        loc='upper center',
        bbox_to_anchor=(0.5, 1.02),
        ncol=2,
        frameon=False,
        fontsize=8,
    )
    return save_figure(figure, 'fig4_wm_path_cpu', output_dir, white_background=True)
