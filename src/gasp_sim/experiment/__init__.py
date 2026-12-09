"""Running models: model definitions, single runs, experiments and their analysis.

- :mod:`gasp_sim.experiment.definition`: what is needed to run a model (ADR-0016);
- :mod:`gasp_sim.experiment.single`: one recorded run;
- :mod:`gasp_sim.experiment.batch`: experiments, batches of paired runs (conditions, grid
  of settings, seeds), in parallel processes (ADR-0023);
- :mod:`gasp_sim.experiment.analyze`: analysis of a finished experiment: tables, figures,
  manifest (ADR-0024);
- :mod:`gasp_sim.experiment.gasp`: the GASP model, with its tables, summaries and metrics
  (ADR-0017, ADR-0024).
"""
