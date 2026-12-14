import argparse
import json
import sys
import uuid

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.model import OllamaAdapter
from hw3.overlay_agent import OverlayAgent
from hw3.overlay_rag import OverlaySearch
from hw3.search_adventure import SearchAdventure
from hw3.session_agent import SessionAgent
from hw3.session_memory import MemoryScope, SessionMemory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--campaign', choices=['A', 'B'], required=True)
    parser.add_argument('--as-of', required=True)
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL)
    parser.add_argument('--adventure')
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit('Потрібен інтерактивний термінал.')
    scope = MemoryScope('local-cli-user', uuid.uuid4().hex, args.campaign)
    memory = SessionMemory(scope)
    if args.adventure:
        memory.set_adventure(scope, args.adventure)
    model = OllamaAdapter(args.model)
    model.inspect()
    with SearchAdventure() as native:
        session = SessionAgent(OverlayAgent(model, OverlaySearch(native, args.campaign)), memory, scope)
        print('/feedback RESPONSE_ID one_sentence|default; /reset; /campaign A|B; /quit')
        try:
            while True:
                text = input('Запит: ')
                if text == '/quit': break
                try:
                    if text.startswith('/feedback '):
                        _, response_id, action = text.split()
                        print(json.dumps(session.feedback(response_id, action), ensure_ascii=False))
                    elif text == '/reset':
                        session.reset(); print('Пам’ять і response IDs очищено.')
                    elif text.startswith('/campaign '):
                        session.switch_campaign(text.split()[1]); print('Кампанію змінено; пам’ять очищено.')
                    elif text.startswith('/'):
                        print('Невідома команда.')
                    else:
                        result = session.run(text, as_of=args.as_of)
                        print(result['answer']); print('response_id='+result['response_id'])
                except ValueError as error:
                    print('Дію відхилено: '+str(error))
        except (EOFError, KeyboardInterrupt):
            pass
        finally:
            session.reset()


if __name__ == '__main__':
    main()
