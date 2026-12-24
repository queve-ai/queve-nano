# Tasks

## 1. Files and batches

- [x] 1.1 Database and secrets, also when upgrading a deployment that exists
- [x] 1.2 Write the failing tests of the API with the library of OpenAI: files, batches, errors of the file, and access of other people
- [x] 1.3 Files and batches in `nano`, published by the entry point

## 2. Worker

- [x] 2.1 Write the failing tests: result, retries, budget exhausted and renewed, key revoked, deadline, cancellation and restart
- [x] 2.2 Worker, with the decision of how many requests to send in one function
- [x] 2.3 The class `batch` in the hook: priority, price and only for the worker
- [x] 2.4 Delete the content that expires

## 3. Check

- [x] 3.1 Batch of 50,000 requests with a restart in the middle, with its time, memory and disk (cancelled before the end: see the design)

## 4. Documentation

- [x] 4.1 Batches in the guide of the API, and their options in the deployment guide
