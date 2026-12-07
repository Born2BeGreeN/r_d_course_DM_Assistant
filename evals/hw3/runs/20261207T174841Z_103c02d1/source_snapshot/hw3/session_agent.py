import uuid

from hw3.session_memory import MemoryScope


class SessionAgent:
    def __init__(self, agent, memory, scope):
        if agent.search.campaign != scope.campaign:
            raise ValueError('SESSION_SCOPE_MISMATCH')
        memory.context(scope)
        self.agent, self.memory, self.scope = agent, memory, scope

    def switch_campaign(self, campaign):
        scope = MemoryScope(self.scope.principal, self.scope.session, campaign)
        if campaign not in ('A', 'B'):
            raise ValueError('ACCESS_DENIED')
        self.memory.switch_campaign(scope)
        self.agent.search.select_campaign(campaign)
        self.scope = scope

    def reset(self):
        self.memory.reset(self.scope)
        self.agent.ledger.reset()

    def feedback(self, response_id, action):
        # Trusted UI/CLI action only; never registered as a model tool.
        self.memory.feedback(self.scope, response_id, action)
        return {'status': 'feedback_applied', 'response_id': response_id, 'action': action}

    def run(self, request, *, as_of=None):
        context = self.memory.context(self.scope)
        generation = self.memory.generation
        scope = self.scope
        result = self.agent.run(request, as_of=as_of, memory_context=context)
        try:
            self.memory.context(scope)
            valid = generation == self.memory.generation and self.scope == scope
        except ValueError:
            valid = False
        if not valid:
            self.agent.ledger.reset()
            return {'status': 'abstain', 'answer': 'Сесію скинуто або строк пам’яті минув; повторіть запит.',
                    'citations': [], 'response_id': uuid.uuid4().hex,
                    'stop_reason': 'memory_invalidated', 'style': 'default',
                    'events': [{'event': 'stop', 'reason': 'memory_invalidated'}]}
        for citation in result['citations']:
            self.agent.ledger.revalidate(citation)
        style = context['summary']['preferences'].get('overlay_answer_style', 'default')
        if style == 'one_sentence' and result['status'] == 'answer' and result['citations']:
            parts = [c['quotation'].rstrip('.!?')+' ['+c['document_id']+'#'+c['locator'].get('anchor', '')+']'
                     for c in result['citations']]
            explanation = result['answer'].splitlines()[-1].rstrip('.').replace('. ', '; ')
            result['answer'] = ('Синтетичні матеріали кампанії '+scope.campaign+
                                ', не факти опублікованої пригоди: '+'; '.join(parts)+'; '+explanation+'.')
        response_id = uuid.uuid4().hex
        entities = []
        for citation in result['citations']:
            row = self.agent.ledger.seen[citation['evidence_id']]
            if row['kind'] == 'synthetic_overlay':
                if len(row['document_id'].encode('utf-8')) > 160:
                    continue
                item = {'name': row['title'].encode('utf-8')[:160].decode('utf-8', errors='ignore'),
                        'source_id': row['document_id']}
                if item not in entities:
                    entities.append(item)
        self.memory.record(scope, request, result['answer'], response_id, entities=entities,
                           kind='overlay_answer' if result['status'] == 'answer' else 'other')
        result['response_id'] = response_id
        result['style'] = style
        result['events'].append({'event': 'memory', 'response_id': response_id, 'style': style,
                                 'generation': self.memory.generation, 'authority': 'context_only'})
        return result
