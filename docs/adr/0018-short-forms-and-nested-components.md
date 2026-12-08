# ADR-0018: Short forms of components and components inside components

- **Status:** Accepted; amended by ADR-0020 (components inside the sections of the
  parameters of a component) and ADR-0021 (components inside the sections of a mapping of
  named sections)
- **Date:** 2026-12-01
- **Amends:** ADR-0014 (configuration files and registry)
- **Related:** ADR-0005 (single replaceable proxy), ADR-0017 (GASP model), dev-conventions
  §9.5 and §9.6, ODD 2.2 and 7.4

## Context

The affective proxy (step 6.2) needs two things the configuration files cannot express yet:

- the control condition is written `proxy: none` (ODD 2.2); until now a component is
  always a block with `type:`;
- the GASP proxy is triggered either by a participation threshold (the article's
  simulation) or by a duration of silence (the article's artefact). The trigger is a
  replaceable part of the proxy only; it has no meaning without it.

Until now, every replaceable part of the model is a slot at the top level of the file (or
of a section), and no component contains another one.

## Decision

1. **Short form.** A component whose settings keep their defaults can be written by its
   name alone: `proxy: none` means `proxy: {type: none}`, everywhere a component is
   expected, inside components too.
   - The short form is expanded **before** the preset is merged. `proxy: gasp` therefore
     keeps the settings the preset gives to the same component, like `proxy: {type: gasp}`
     would; choosing another component replaces the block of the preset (ADR-0014).
   - A block of the file that does not repeat `type` takes the component of the preset;
     short forms inside it are expanded accordingly.
   - If the component has a setting without default, the missing setting is reported with
     an explanation: `proxy → trigger → level: required setting is missing; 'trigger:
     strict' is written in short form, which needs a default for every setting: write it as
     a block with 'type: strict' and this setting`.
   - The resolved configuration (ADR-0014) is always written as blocks, with every setting.
   - Presets may use short forms as well.
2. **No component or preset named like a YAML boolean.** The names `yes`, `no`, `on`,
   `off`, `true`, `false` and `null` are refused when a component or a preset is
   registered: YAML 1.1 reads `proxy: off` as `false`, so such a component could not be
   chosen by name. Extension points are never chosen by name in a file and are not
   concerned.
3. **Components inside components.** The parameters of a component may contain slots,
   declared exactly as in a schema (`Annotated[ComponentParameters, Slot(POINT,
   default=...)]`). The rule of placement is:
   - **at the top level** (of the file or of a section): the components the model uses
     directly (rhythm, reading habit, perception, climate rule, expression, proxy);
   - **inside a component**: the components that exist only for it (the trigger of the
     GASP proxy).

   ```yaml
   proxy:
     type: gasp
     trigger:
       type: participation
       threshold: 0.5
       window_hours: 0.5
     celebrating_hours: 0.5
   ```

   Everything works inside components as at the top level: strict validation, errors
   located through the components (`proxy → trigger → threshold: must be at most 1`),
   suggestions of names, merging with presets, durations checked against the time grid,
   resolved configuration, JSON Schema.
4. **Building.** `Registry.create` builds the components inside a component first, then
   calls its factory with the parameters and a mapping of the built components, by name of
   parameter: `factory(parameters, components)`. A component without components inside is
   still built with `factory(parameters)`.
5. **No recursion.** A component cannot contain, directly or not, a component of its own
   extension point; binding such a schema is an error.

## Implementation notes

- `Slot` and `slot_of` move to `gasp_sim.config.base`, so that the registry can recognise
  slots inside parameters without an import cycle; `gasp_sim.config.schema` and
  `gasp_sim.api` still export `Slot`.
- `SlotBinding.nested` holds the slots inside the parameters of each component, relative
  to the component; `SlotBinding.slots_of(name)` returns them.
- The loader now loads plugins, binds the schema, expands short forms (of the preset, then
  of the file, with the values of the preset at hand), merges the preset, then validates.
- The former message for a component name written where a block was expected is replaced
  by: `must be the name of a <point> or a group of settings with 'type' (got …);
  available: …`, with the hint on YAML booleans when relevant.

## Alternatives considered

- **Keep every component at the top level**, with two proxy components
  (`gasp_participation`, `gasp_silence`): no change to the loader, but one more proxy for
  every variant (graduated alert, habituation), and an alternative `proxy_trigger` slot at
  the top level would be a setting without effect with `proxy: none`.
- **A plain choice field** (`trigger: participation`) with the parameters of every
  trigger in the proxy: the parameters of the other trigger would be settings without
  effect, and a plugin could not add a trigger without rewriting the proxy.
- **Expanding short forms after merging the preset**: `proxy: gasp` would then drop the
  settings that the preset gives to the GASP proxy.
- **`proxy: null` for the control condition**: `null` reads as "not set, use the default",
  not as "no proxy".
- **Recursive components** (a trigger made of triggers): useful for combinations, but
  binding them needs forward references; left out until needed.

## Consequences

- Researchers write `proxy: none`, `reading: unread` or `trigger: silence` when the
  defaults suit them.
- Developers declare components that contain components the same way as schemas; their
  factory receives the built components.
- Configuration files of earlier steps are unchanged: blocks remain valid.

## Revisit when

- recursive components become necessary; or
- users find the inference of a component from the preset (a block without `type`)
  confusing.
