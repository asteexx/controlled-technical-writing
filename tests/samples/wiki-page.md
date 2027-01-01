---
title: Order service
summary: A robust, seamless, and powerful service that leverages the queue!
verified: 2026-11-20
sources:
  - repo://services/orders/README.md
  - repo://services/orders/src/handler.py#L10-L42
tags: [orders, queue; billing]
---

# Order service

The order service receives orders from the web shop and puts each order in the queue.[^1] The billing service reads the queue.

## Flow

The diagram shows the path of one order:

```mermaid
flowchart LR
    A[Web shop] --> B["Order service (API)"]
    B --> C[(Order queue)]
    C --> D[Billing service]
```

## Settings

| Setting | Meaning | Default |
|---|---|---|
| `QUEUE_URL` | Address of the queue | `amqp://localhost:5672` |
| `MAX_RETRIES` | Number of retries for one order | 3 |

The handler reads the settings at start.[^2] For the queue client, see repo://services/orders/src/queue_client.py or the [client tests](repo://services/orders/tests/test_queue.py#L5).

[^1]: Evidence: [handler](repo://services/orders/src/handler.py#L10-L42).
[^2]: Evidence: repo://services/orders/src/settings.py#L1-L20.
