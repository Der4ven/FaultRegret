---
tags: [faultregret, example]
---
# Retry policy

Checkout service, payment API with blips and incidents. Only "backoff, then authorize later" is safe in the worst
case; a rule of "fewer than 150 failed checkouts a month" accepts policies that cost $600–700 a month. The spec is
`skills/faultregret/assets/study-template.json`. Playbook: [[Retries and timeouts]].
