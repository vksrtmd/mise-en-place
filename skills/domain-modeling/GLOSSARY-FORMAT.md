# GLOSSARY.md Format

## Structure

```md
# {Context Name}

{One or two sentence description of what this context is and why it exists.}

## Language

**Order**:
{A one or two sentence description of the term}
_Avoid_: Purchase, transaction

**Invoice**:
A request for payment for an **Order**, sent to its **Customer** after delivery.
_Avoid_: Bill, payment request

**Customer**:
A person or organization that places an **Order**.
_Avoid_: Client, buyer, account
```

## Rules

- **Be opinionated.** When multiple words exist for the same concept, pick the best one and list the others under `_Avoid_`.
- **Keep definitions tight.** One or two sentences max. Define what it IS, not what it does.
- **Bold other glossary terms inside a definition**, and let the sentence around each say how the two relate.
- **Only include terms specific to this context.** General programming concepts (timeouts, error types, utility patterns) don't belong even if the project uses them extensively.
- **Group terms under subheadings** when clusters emerge; otherwise a flat list.

## Single vs multi-context repos

A single-context repo has one `GLOSSARY.md` at the root. A multi-context repo has a `GLOSSARY-MAP.md` at the root, listing the contexts, where they live, and how they relate to each other:

```md
# Glossary Map

## Contexts

- [Ordering](./src/ordering/GLOSSARY.md): receives and tracks customer orders
- [Billing](./src/billing/GLOSSARY.md): generates invoices and processes payments
- [Fulfillment](./src/fulfillment/GLOSSARY.md): manages warehouse picking and shipping

## Relationships

- **Ordering → Fulfillment**: Ordering emits `OrderPlaced` events; Fulfillment consumes them to start picking
- **Fulfillment → Billing**: Fulfillment emits `ShipmentDispatched` events; Billing consumes them to generate invoices
- **Ordering ↔ Billing**: Shared types for `CustomerId` and `Money`
```

With a `GLOSSARY-MAP.md`, read it to find the contexts and infer which one the topic belongs to; if unclear, ask. With only a root `GLOSSARY.md`, it is one context. With neither, create the root `GLOSSARY.md` when the first term is resolved.
