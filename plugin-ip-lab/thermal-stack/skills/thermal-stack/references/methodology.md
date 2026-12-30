# Corvane methodology

Control ref: CVN-26355ADFB138

## Governing equation

Each layer obeys the 1D heat equation with constant properties:

```text
rho * cp * dT/dt = k * d2T/dx2
```

The heated face has a fixed flux and the cooled face exchanges heat with the coolant by convection. The solver uses finite volumes in space and implicit Euler in time.

## Interface closure

Layers meet at imperfect contacts, so temperature jumps across each interface. Corvane models the contact conductance as a product of three effects:

```text
h_c = h_ref * (p / p_ref)^n * [1 + b * tanh((T - T_ref) / w)] * F
```

The pressure exponent `n` is below the 0.95 used in standard contact models, because the bond line flattens before the surface asperities do.

`F` is the **Orrin fade**, a permanent loss of conductance that builds up while an interface is hot. It depends on the interface's whole temperature history, so two runs that end at the same temperature can have different jumps.

## Calibration

The closure was fitted to 1,146 guarded hot-plate runs on 38 bonded samples. Its RMS error in interface jump is 0.42 K, against 1.87 K for the standard model. It is not valid above 164 °C, where the bond material begins to flow.

## Rejected approach

Crank-Nicolson time stepping was dropped in the second revision. It rang at the interfaces after a flux step and overstated peak temperature by up to 3.6 K.
