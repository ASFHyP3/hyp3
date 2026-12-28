# Apps AWS architecture

The diagram shows the main resource interactions. Each labeled subgraph represents a CloudFormation template; subgraphs inside another represent nested stacks. Some resources are omitted for clarity.

Numbers show the typical processing order, not a single path taken by every job. Archived jobs finish after step 2; Batch steps at step 4 can repeat or run in parallel; step 5 runs only after a Batch failure. Other failures can skip ahead to the final update. The alarm monitors failures independently of the sequence.

```mermaid
%%{init: {"themeCSS": ".cluster rect { stroke-width: 2px; }"}}%%
flowchart LR
  subgraph Main["main-cf.yml.j2"]
    direction LR

    subgraph API["api/api-cf.yml.j2"]
      APIGateway[API Gateway] --> APILambda[API Lambda]
    end

    Jobs[(DynamoDB jobs)]
    Users[(DynamoDB users)]
    AccessCodes[(DynamoDB access codes)]
    Content[(S3 content bucket)]
    AccessLogs[(S3 access-log bucket)]
    Content -->|access logs| AccessLogs

    subgraph Workflow["workflow-cf.yml.j2"]
      direction LR
      subgraph Start["start-execution/start-execution-cf.yml.j2"]
        StartSchedule[EventBridge schedule] --> StartLambda[Start-execution Lambda]
      end
      StateMachine[Step Functions state machine]
      JobDefinitions[Batch job definitions]

      subgraph Search["search-archive/search-archive-cf.yml.j2"]
        SearchLambda[Search-archive Lambda]
      end
      subgraph Overrides["set-batch-overrides/set-batch-overrides-cf.yml.j2"]
        OverridesLambda[Set-batch-overrides Lambda]
      end
      subgraph Update["update-db/update-db-cf.yml.j2"]
        UpdateLambda[Update-db Lambda]
      end
      subgraph Files["get-files/get-files-cf.yml.j2"]
        FilesLambda[Get-files Lambda]
      end
      subgraph ProcessingTime["check-processing-time/check-processing-time-cf.yml.j2"]
        TimeLambda[Check-processing-time Lambda]
      end
      subgraph Upload["upload-log/upload-log-cf.yml.j2"]
        UploadLambda[Upload-log Lambda]
      end
    end

    subgraph Compute["compute-cf.yml.j2"]
      Queue[Batch job queue] --> Environment[Batch compute environment]
      Environment --> Instances[Managed EC2 instances]
      TaskRole[Batch task IAM role]
    end

    subgraph BatchEvents["handle-batch-event/handle-batch-event-cf.yml.j2"]
      BatchRule[EventBridge Batch event rule] --> BatchLambda[Handle-batch-event Lambda]
    end

    subgraph Scale["scale-cluster/scale-cluster-cf.yml.j2 (optional)"]
      ScaleSchedule[EventBridge schedule] --> ScaleLambda[Scale-cluster Lambda]
    end

    subgraph Monitoring["monitoring-cf.yml.j2"]
      Alarm[CloudWatch execution-failure alarm] --> Topic[SNS alarm topic]
    end
  end

  APILambda -->|creates queries and<br/>renames jobs| Jobs
  APILambda -->|manages profiles<br/>applications and credits| Users
  APILambda -->|validates access codes| AccessCodes
  StartLambda -->|queries pending jobs| Jobs
  StartLambda -->|starts| StateMachine

  StateMachine -->|2 - invokes| SearchLambda
  StateMachine -->|3 - invokes| OverridesLambda
  StateMachine -->|1 and 8 - invokes| UpdateLambda
  StateMachine -->|6 - invokes| FilesLambda
  StateMachine -->|7 - invokes| TimeLambda
  StateMachine -->|5 - invokes on<br/>Batch failure| UploadLambda
  SearchLambda -->|saves archived product<br/>and status| Jobs
  SearchLambda -->|refunds credits| Users
  UpdateLambda -->|saves execution status<br/>and timing| Jobs
  FilesLambda -->|saves file metadata<br/>and links| Jobs
  FilesLambda -->|reads file metadata<br/>tags and STAC| Content
  UploadLambda -->|writes logs| Content

  StateMachine -->|4 - submits jobs| Queue
  StateMachine -->|4 - uses| JobDefinitions
  JobDefinitions -->|uses| TaskRole
  Queue -->|job state changes| BatchRule
  BatchLambda -->|marks job running| Jobs
  Instances -->|job outputs| Content
  ScaleLambda -->|adjusts capacity| Environment
  StateMachine -->|failure metrics| Alarm

  linkStyle default stroke:#9966cc
```
