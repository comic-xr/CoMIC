"""Input-workload mapping, complete-service response, and BA quality figures."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.patches import Rectangle

from figure_data import FigureDataset, expect_rows
from figure_style import (
    BLUE, GRAY, GREEN, INK, LIGHT, MODEL_IDS, MODEL_NAMES, ORANGE, PURPLE,
    clean_input_axes, configure_plot_style, label_model_rows,
    plt, save_figure,
)

def plot_input_mapping(dataset: FigureDataset, output_dir: Path) -> dict[str, Any]:
    """Render twelve-scene input-size effects on workload and held-out quality."""
    configure_plot_style('input')
    mapping_table = (
        dataset.table('input_mapping_quality.csv')
        .set_index('model_id')
        .loc[MODEL_IDS]
        .reset_index()
    )
    figure = plt.figure(figsize=(7.16, 3.15))
    layout = figure.add_gridspec(
        1,
        4,
        width_ratios=[2.0, 1.0, 1.0, 1.0],
        left=0.165,
        right=0.985,
        bottom=0.19,
        top=0.79,
        wspace=0.15,
    )
    # Workload ratios and quality changes retain their separate units.
    workload_axis = figure.add_subplot(layout[0])
    workload_axis.set_xlim(-0.5, 2.5)
    label_model_rows(workload_axis, True)
    workload_axis.axis('off')
    for (model_index, model_name) in enumerate(MODEL_NAMES):
        workload_axis.text(-0.58, model_index, model_name, ha='right', va='center', fontsize=8.3)
    column_headings = ['Grid\nratio', 'GS\nratio', 'GS change\n(thousands)']
    for (column_index, heading) in enumerate(column_headings):
        workload_axis.text(
            column_index,
            -0.9,
            heading,
            ha='center',
            va='bottom',
            fontsize=8,
            weight='bold',
        )
    for (model_index, row) in mapping_table.iterrows():
        workload_values = [
            row.grid_ratio_mean,
            row.gaussians_ratio_mean,
            row.gaussians_delta_mean / 1000,
        ]
        workload_labels = [
            f'{workload_values[0]:.2f}',
            f'{workload_values[1]:.4f}',
            f'{workload_values[2]:+.1f}' if workload_values[2] else '0.0',
        ]
        for (column_index, label) in enumerate(workload_labels):
            changed_grid = column_index == 0 and workload_values[0] != 1
            changed_representation = (
                column_index == 1 and abs(workload_values[1] - 1) > 0.1
            )
            if changed_grid or changed_representation:
                shade = '#E4EDF3'
            else:
                shade = LIGHT if model_index % 2 == 0 else 'white'
            workload_axis.add_patch(Rectangle(
                (column_index - 0.48, model_index - 0.46),
                0.96,
                0.92,
                fc=shade,
                ec='white',
                lw=1,
                zorder=1,
            ))
            workload_axis.text(
                column_index,
                model_index - 0.07,
                label,
                ha='center',
                va='center',
                fontsize=8.5,
                zorder=2,
            )
        if row.gaussians_direction == 'all increase':
            workload_axis.text(
                2,
                model_index + 0.23,
                '12/12 up',
                ha='center',
                va='center',
                fontsize=8,
                color=ORANGE,
            )
        elif row.gaussians_direction == 'all decrease':
            workload_axis.text(
                2,
                model_index + 0.23,
                '12/12 down',
                ha='center',
                va='center',
                fontsize=8,
                color=BLUE,
            )
        elif row.gaussians_direction == 'mixed':
            workload_axis.text(
                2,
                model_index + 0.23,
                'mixed',
                ha='center',
                va='center',
                fontsize=8,
                color=GRAY,
            )
        else:
            workload_axis.text(
                2,
                model_index + 0.23,
                'unchanged',
                ha='center',
                va='center',
                fontsize=8,
                color=GRAY,
            )
    workload_axis.set_title('(a) Native workload', x=0.5, y=1.22, pad=3)
    # Each quality panel uses scene means and scene ranges from P2.
    quality_metrics = [
        ('psnr', '(b) PSNR (dB)', (-2.35, 2.1), [-2, 0, 2], 1),
        ('ssim', '(c) SSIM', (-0.16, 0.16), [-0.15, 0, 0.15], 1),
        ('lpips', '(d) LPIPS', (-0.06, 0.17), [0, 0.08, 0.16], -1),
    ]
    for (
        column_index,
        (metric, title, limits, ticks, favorable_direction),
    ) in enumerate(quality_metrics, 1):
        quality_axis = figure.add_subplot(layout[column_index])
        label_model_rows(quality_axis)
        clean_input_axes(quality_axis)
        quality_axis.set_xlim(*limits)
        quality_axis.set_xticks(ticks)
        quality_axis.axvline(0, color=GRAY, lw=0.8)
        quality_axis.set_title(title, y=1.22, pad=3, fontsize=8.5)
        quality_axis.set_xlabel('Input-size change', fontsize=7.5)
        for (model_index, row) in mapping_table.iterrows():
            mean_effect = row[f'{metric}_delta_mean']
            minimum_effect = row[f'{metric}_delta_minimum']
            maximum_effect = row[f'{metric}_delta_maximum']
            color = GREEN if favorable_direction * mean_effect > 0 else ORANGE
            quality_axis.plot(
                [minimum_effect, maximum_effect],
                [model_index, model_index],
                color=GRAY,
                lw=1.1,
                zorder=2,
            )
            quality_axis.scatter(mean_effect, model_index, s=22, color=color, zorder=3)
            annotation = f'{mean_effect:+.3f}'
            quality_axis.text(
                np.mean(limits),
                model_index + 0.28,
                annotation,
                ha='center',
                va='center',
                fontsize=8,
                color=color,
                bbox={'facecolor': 'white', 'edgecolor': 'none', 'alpha': 0.7, 'pad': 0.2},
            )
    return save_figure(figure, 'fig5_input_mapping_quality', output_dir, white_background=False)


def plot_input_service_response(dataset: FigureDataset, output_dir: Path) -> dict[str, Any]:
    """Render four-scene input-size contrasts at the native and prepare-to-ready endpoints."""
    configure_plot_style('input')
    service_table = dataset.table('input_size_service_scenes.csv')
    native_column = 'scene_mean_delta.native_request_seconds'
    ready_column = 'scene_mean_delta.prepare_to_ready_seconds'
    (figure, (native_axis, ready_axis)) = plt.subplots(
        1,
        2,
        figsize=(7.16, 3.05),
        gridspec_kw={'width_ratios': [1.05, 1.05]},
    )
    figure.subplots_adjust(left=0.165, right=0.98, bottom=0.19, top=0.85, wspace=0.57)
    for (model_index, model_id) in enumerate(MODEL_IDS):
        scene_rows = service_table[
            (service_table.model_id == model_id)
            & (service_table.contrast == 'input_minus_reference_res50')
        ]
        expect_rows(scene_rows, 4, f'{model_id} input-size scene means')
        scene_values = scene_rows[native_column].values
        color = ORANGE if scene_values.mean() > 0 else BLUE
        native_axis.plot(
            [scene_values.min(), scene_values.max()],
            [model_index, model_index],
            color=color,
            lw=1,
        )
        native_axis.scatter(scene_values, np.repeat(model_index, 4), color=color, s=13, alpha=0.35)
        native_axis.scatter(scene_values.mean(), model_index, color=color, s=28, zorder=4)
        native_axis.text(
            scene_values.mean(),
            model_index + 0.27,
            f'{scene_values.mean():+.3f}',
            ha='center',
            va='center',
            fontsize=8,
            color=color,
            bbox={'facecolor': 'white', 'alpha': 0.8, 'edgecolor': 'none', 'pad': 0.2},
        )
    label_model_rows(native_axis, True)
    clean_input_axes(native_axis)
    native_axis.axvline(0, color=GRAY, lw=0.8)
    native_axis.set_xlim(-16, 4)
    native_axis.set_xticks([-15, -10, -5, 0])
    native_axis.set_xlabel('Change in native request (s)')
    native_axis.set_title('(a) Six systems, 50 Mbps', loc='left', pad=11)
    labels = []
    service_conditions = [
        ('worldmirror2', 'res50', 'WM, 50 Mbps', BLUE),
        ('worldmirror2', 'res2', 'WM, 2 Mbps', ORANGE),
        ('zipsplat', 'res50', 'Zip, 50 Mbps', BLUE),
        ('zipsplat', 'res2', 'Zip, 2 Mbps', ORANGE),
    ]
    for model_index, (model_id, profile, label, color) in enumerate(service_conditions):
        scene_rows = service_table[
            (service_table.model_id == model_id)
            & (service_table.contrast == 'input_minus_reference_' + profile)
        ]
        expect_rows(scene_rows, 4, f'{model_id} input-size scene means')
        scene_values = scene_rows[ready_column].values
        labels.append(label)
        ready_axis.plot(
            [scene_values.min(), scene_values.max()],
            [model_index, model_index],
            color=color,
            lw=1,
        )
        ready_axis.scatter(scene_values, np.repeat(model_index, 4), color=color, s=14, alpha=0.4)
        ready_axis.scatter(scene_values.mean(), model_index, color=color, s=30, zorder=4)
        ready_axis.text(
            scene_values.mean(),
            model_index + 0.23,
            f'{scene_values.mean():+.3f}',
            ha='center',
            va='center',
            fontsize=8,
            color=color,
            bbox={'facecolor': 'white', 'alpha': 0.85, 'edgecolor': 'none', 'pad': 0.3},
        )
    ready_axis.set_yticks(range(4), labels)
    ready_axis.set_ylim(3.55, -0.55)
    ready_axis.set_xlim(-40, 5)
    ready_axis.set_xticks([-40, -20, 0])
    ready_axis.axvline(0, color=GRAY, lw=0.8)
    clean_input_axes(ready_axis)
    ready_axis.spines['left'].set_visible(False)
    ready_axis.tick_params(axis='y', length=0)
    ready_axis.set_xlabel('Change in prepare-to-ready (s)')
    ready_axis.set_title('(b) Complete service response', loc='left', pad=11)
    return save_figure(figure, 'fig6_input_network_service', output_dir, white_background=False)


def plot_zip_budget_quality(dataset: FigureDataset, output_dir: Path) -> dict[str, Any]:
    """Render paired Zip BA policies with scene-equal quality differences."""
    configure_plot_style('input')
    policy_table = dataset.table('zip_policy_scene_means.csv')
    paired_table = dataset.table('zip_policy_pairs.csv')
    # Technical repeats are averaged within each scene before scene-equal plotting.
    paired_scene_means = (
        paired_table.groupby(['scene', 'config', 'policy'])
        .mean(numeric_only=True)
        .reset_index()
    )
    policies = ['preBA', 'joint16', 'joint32', 'joint64', 'native']
    policy_labels = ['None', '16', '32', '64', 'Native']
    input_configurations = [
        ('reference', BLUE, 'o', 'Reference input'),
        ('lowerres', ORANGE, 's', 'Smaller input'),
    ]
    (figure, axes) = plt.subplots(1, 3, figsize=(7.16, 2.95))
    figure.subplots_adjust(left=0.09, right=0.985, bottom=0.22, top=0.78, wspace=0.48)
    for (
        configuration_index,
        (configuration, color, marker, label),
    ) in enumerate(input_configurations):
        quality_panels = [
            (axes[0], policy_table, 'ba_seconds'),
            (axes[1], paired_scene_means, 'psnr_minus_native'),
            (axes[2], paired_scene_means, 'lpips_minus_native'),
        ]
        for panel_index, (axis, metric_table, metric_column) in enumerate(quality_panels):
            policy_means = []
            for (policy_index, policy) in enumerate(policies):
                scene_rows = metric_table[
                    (metric_table.config == configuration)
                    & (metric_table.policy == policy)
                ]
                expect_rows(scene_rows, 4, f'{configuration}/{policy} scene means')
                scene_values = scene_rows[metric_column].values
                policy_means.append(scene_values.mean())
                point_position = policy_index + (-0.045 if configuration_index == 0 else 0.045)
                axis.plot(
                    [point_position, point_position],
                    [scene_values.min(), scene_values.max()],
                    color=color,
                    alpha=0.32,
                    lw=0.9,
                )
                axis.scatter(
                    np.repeat(point_position, 4),
                    scene_values,
                    s=9,
                    color=color,
                    alpha=0.24,
                    zorder=2,
                )
            axis.plot(
                np.arange(5) + (-0.045 if configuration_index == 0 else 0.045),
                policy_means,
                color=color,
                marker=marker,
                lw=1.2,
                ms=3.6,
                label=label,
                zorder=3,
            )
            if panel_index == 0:
                native_rows = policy_table[
                    (policy_table.config == configuration)
                    & (policy_table.policy == 'native')
                ]
                native_steps = native_rows.joint_steps.mean()
                axis.annotate(
                    f'{native_steps:.1f} steps',
                    (4 + (-0.045 if configuration_index == 0 else 0.045), policy_means[-1]),
                    xytext=(-48, 8 if configuration_index == 0 else 20),
                    textcoords='offset points',
                    fontsize=8,
                    color=color,
                )
    for axis in axes:
        axis.set_xticks(range(5), policy_labels, rotation=35, ha='right')
        axis.set_xlim(-0.35, 4.4)
        axis.set_xlabel('Joint-stage policy', fontsize=8)
        axis.grid(axis='y', color='#E4E8EB', lw=0.6)
        axis.set_axisbelow(True)
        axis.spines[['top', 'right']].set_visible(False)
    axes[0].set_title('(a) BA work and time', loc='left', pad=12)
    axes[0].set_ylabel('BA time (s)')
    axes[0].set_ylim(bottom=0)
    axes[1].set_title('(b) PSNR change', loc='left', fontsize=8.4, pad=12)
    axes[1].set_ylabel('PSNR difference (dB)')
    axes[1].axhline(0, color=GRAY, lw=0.8)
    axes[2].set_title('(c) LPIPS change', loc='left', fontsize=8.4, pad=12)
    axes[2].set_ylabel('LPIPS difference')
    axes[2].axhline(0, color=GRAY, lw=0.8)
    figure.legend(
        *axes[0].get_legend_handles_labels(),
        loc='upper center',
        bbox_to_anchor=(0.53, 1.0),
        frameon=False,
        ncol=2,
        fontsize=8.5,
    )
    return save_figure(figure, 'fig7_zip_budget_quality', output_dir, white_background=False)
