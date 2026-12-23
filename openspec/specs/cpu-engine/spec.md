# cpu-engine Specification

## Purpose

A model served without a GPU, so that development and continuous integration follow
the same path as a real request.

## Requirements

### Requirement: Engine on CPU

The development environment SHALL serve a small model with llama.cpp on CPU only.

#### Scenario: Machine without a GPU

- **WHEN** the environment starts on a machine without a GPU
- **THEN** the model answers through the gateway

### Requirement: Verified model

The model file MUST be downloaded from a fixed revision and its SHA-256 checked
before it is served.

#### Scenario: Wrong checksum

- **WHEN** the downloaded file does not match the expected checksum
- **THEN** the file is discarded and the engine does not start
