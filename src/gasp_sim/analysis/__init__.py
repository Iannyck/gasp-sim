"""Analysis of experiments: metrics, paired differences, intervals, curves (ADR-0024, ADR-0025).

- :mod:`~gasp_sim.analysis.metrics`: kinds of metrics declared by a model;
- :mod:`~gasp_sim.analysis.stats`: Student intervals, log-odds, Gini coefficient;
- :mod:`~gasp_sim.analysis.core`: comparison of the conditions of an experiment;
- :mod:`~gasp_sim.analysis.files`: reading of summaries, writing of the tables;
- :mod:`~gasp_sim.analysis.settings`: settings of the section ``analysis`` of an
  experiment file.

This layer does not depend on the experiment layer nor on the figures; the figures
(:mod:`gasp_sim.viz`) use its results.
"""
