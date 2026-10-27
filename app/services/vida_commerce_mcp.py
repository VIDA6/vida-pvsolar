"""Single-project quota on the existing MCP tool, without changing its schema."""
import json
import psycopg
from . import vida_commerce as policy
from . import vida_commerce_store as store


def single_project_result(principal, tool_name: str, arguments: dict):
    if not isinstance(arguments, dict):
        return None
    if not policy.enabled() or tool_name != 'engineering_pipeline_run':
        return None
    # Defense in depth: an inner middleware must not execute before scope checks.
    from app.auth import authorize_principal, mcp_tool_policy
    rule = mcp_tool_policy(tool_name)
    if not rule or not authorize_principal(principal, required_scope=rule.required_scope,
            allowed_roles=rule.allowed_roles, resource=None)[0]:
        return None
    try:
        issuer, subject = policy.identity(principal)
        from app.platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
        from pydantic import ValidationError
        try:
            data = UnifiedEngineeringPipelineRequest.model_validate(arguments.get('data'))
        except ValidationError:
            return {'isError': True, 'content': [{'type': 'text', 'text': 'Project input is invalid; the evaluation credit was not consumed.'}]}
        with store._connect() as conn:
            conn.row_factory = store.dict_row
            # Prefer the already-purchased project's report before an unused credit.
            row = conn.execute('''SELECT e.provider_id FROM vida_commerce.entitlements e
                JOIN vida_commerce.orders o ON o.id=e.order_id
                LEFT JOIN vida_commerce.reports r ON r.provider_id=e.provider_id
                WHERE o.issuer=%s AND o.subject=%s AND o.plan_key='one_time'
                AND (r.project_id=%s OR (r.id IS NULL AND NOT e.revoked))
                ORDER BY (r.id IS NOT NULL) DESC,o.created_at LIMIT 1''',
                (issuer, subject, data.project_id)).fetchone()
        if not row:
            return None
        def run(payload):
            from app.services.engineering_pipeline import run_engineering_pipeline
            return run_engineering_pipeline(UnifiedEngineeringPipelineRequest.model_validate(payload)).model_dump(mode='json')
        evaluated = store.evaluate(issuer, subject, row['provider_id'], data.model_dump(mode='json'), run)
        result = evaluated['result']
        result['vida_purchase_report_id'] = evaluated.get('report_id')
        return {'isError': False, 'content': [{'type': 'text', 'text': json.dumps(result,ensure_ascii=False)}], 'structuredContent': result}
    except (policy.CommerceError, psycopg.Error, OSError):
        return {'isError': True, 'content': [{'type': 'text', 'text': 'Project evaluation or purchase verification is unavailable. Do not pay again.'}]}
