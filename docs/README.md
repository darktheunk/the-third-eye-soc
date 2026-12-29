# TheThirdEYE documentation

Start with [local setup](../README.md#local-setup), then run the [flow walkthrough](demo_script.md).

## Operating the application

| Guide | Use it to |
| --- | --- |
| [API access](backend-auth.md) | Configure Supabase sessions, roles and WebSocket authentication |
| [Supabase OAuth](SUPABASE_OAUTH_SETUP.md) | Set up provider sign-in |
| [Redis intake](redis-intake.md) | Switch from SQL polling to Redis Streams |
| [Local map](local-map.md) | Configure local mapping |
| [Notifications](notifications.md) | Configure alert delivery |
| [Blockchain](blockchain_design.md) | Check contract compatibility and verification scope |
| [Team workflow](team_workflow.md) | Coordinate contributions |

## Design references

These documents describe design goals and specifications. Check the [current runtime](../README.md#current-data-flow) for implemented paths and the [SQL schema](../data/supabase_schema.sql) for table definitions.

- [Architecture proposal](architecture.md)
- [Bot specifications](bot_specs.md)
- [Feature engineering](feature_engineering.md)
- [Alert schema](alert_schema.md)
