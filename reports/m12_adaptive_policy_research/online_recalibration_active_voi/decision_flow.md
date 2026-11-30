```mermaid
flowchart LR
 A[Arrival and domain] --> B[Use current qhat interval] --> C[P4 full-test value vs now]
 C -->|P4 selects F| D[8h FCFS server]
 C -->|P4 selects now| E{Online arm?}
 E -->|Passive| F[No extra test]
 E -->|Random| G[Random budget check]
 E -->|Active| H[Past-only future VOI and incremental net value]
 G -->|selected| D
 H -->|positive and budget| D
 G -->|not selected| I[Now decision]
 H -->|not selected| I
 D --> J[Completion reveals SOH] --> K[Update domain qhat] --> B
```

Pilot simplification: single-center F-only proxy. The M route, full NetTwin/M12 state loop, routing, storage and transport are not simulated.
