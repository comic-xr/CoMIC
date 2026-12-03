"""Shared print-size styling for the student-report runtime figures."""
from pathlib import Path
import csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent/'evidence'
BLUE = '#0072B2'
ORANGE = '#D55E00'
GREEN = '#009E73'
GREY = '#69727A'
plt.rcParams.update({
    'font.family': 'serif', 'font.serif': ['Times New Roman','DejaVu Serif'],
    'font.size': 9, 'axes.labelsize': 9, 'axes.titlesize': 9,
    'xtick.labelsize': 8.5, 'ytick.labelsize': 8.5, 'legend.fontsize': 8.5,
    'pdf.fonttype': 42, 'ps.fonttype': 42, 'figure.dpi': 150, 'savefig.dpi': 300,
    'axes.spines.top': False, 'axes.spines.right': False,
    'axes.linewidth': 0.7, 'lines.linewidth': 1.4, 'lines.markersize': 3.8,
    'xtick.major.width': 0.7, 'ytick.major.width': 0.7,
    'text.usetex': False, 'mathtext.fontset': 'stix',
})


def rows(name):
    with (EVIDENCE/name).open(newline='') as f:
        return list(csv.DictReader(f))


def save(fig, name):
    for extension in ('pdf','png'):
        fig.savefig(HERE/f'{name}.{extension}', dpi=300, facecolor='white')
    print(f'Saved {name}.pdf and .png')


def grid(ax):
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='#DCE1E5', linewidth=0.5)
