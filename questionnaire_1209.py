"""Figma 실험 설문인터뷰 1209, page 990:2 / text 990:4 (read 2026-12-08).

Only new questionnaires use this definition. Previous responses retain their version.
"""
VERSION = '2026-12-09'


def question(key, label, kind='text', audience='operator', **extra):
    return dict(id=key, label=label, kind=kind, audience=audience, required=True, **extra)


def scale(key, label, low, high, **extra):
    return question(key, label, 'seven', 'tablet', ends=[low, high], **extra)


def affect(prefix):
    return [
        scale(prefix+'a', '방금 주행하는 동안 얼마나 불안하셨나요?', '전혀 불안하지 않았다', '매우 불안했다'),
        scale(prefix+'b', '방금 주행하는 동안 얼마나 답답하셨나요?', '전혀 답답하지 않았다', '매우 답답했다'),
    ]


def urge(key):
    return scale(key, '차의 주행에 얼마나 직접 개입하고 싶으셨나요?', '전혀 개입하고 싶지 않았다', '매우 개입하고 싶었다')


def information(key):
    return scale(key, '주행 중 차량의 판단 이유를 얼마나 알고 싶으셨나요?', '전혀 알고 싶지 않았다', '매우 알고 싶었다')


OFF = [*affect('X2'), urge('X3c'), information('X5'),
    question('X1', '방금 주행에서 어떤 일이 있었는지 말씀해 주세요.'),
    question('X3a', '주행 중 차량에 특정 행동을 요청하고 싶었던 순간이 있었나요?', 'yesno'),
    question('X3b', '있었다면 언제였나요?', answer_when='X3a', display_parent='X3a'),
    question('X4', '어떤 행동을 요청하고 싶으셨나요?', answer_when='X3a', display_parent='X3a'),
    question('X6', '왜 해당 행동을 요청하고 싶으셨나요?', answer_when='X3a', display_parent='X3a'),
    question('X7a', '주행 중 차량에 대해 알고 싶었던 정보가 있었나요?', 'yesno'),
    question('X7b', '어떤 정보였나요?', answer_when='X7a'),
    question('X7c', '왜 해당 정보가 필요하셨나요?', answer_when='X7a')]

ON = [question('O1a', '주행 중 AI 알림을 보셨나요?', 'yesno', 'tablet'),
    scale('O8_expectation', '선택하신 대응은 원래 원하셨던 대응에 대한 기대를 어느 정도 충족했나요?',
          '기대에 크게 못 미쳤다', '기대를 크게 넘어섰다',
          scale_labels=['기대에 크게 못 미쳤다', '기대에 못 미쳤다', '기대에 다소 못 미쳤다',
                        '기대에 부합했다', '기대를 다소 넘어섰다', '기대를 넘어섰다', '기대를 크게 넘어섰다']),
    *affect('O6'), urge('O6c'),
    scale('O6d', '상황을 내가 얼마나 통제할 수 있다고 느끼셨나요?', '전혀 통제할 수 없다고 느꼈다', '충분히 통제할 수 있다고 느꼈다'),
    scale('O6e', '주행 중 상황을 얼마나 이해할 수 있었나요?', '전혀 이해하지 못했다', '충분히 이해했다'),
    information('O8_information'),
    question('O2', '알림을 열어보지 않으신 이유가 무엇인가요?', when='unopened'),
    question('O3_open', '상세 화면을 열어보신 이유가 무엇인가요?', when='explainedOnly'),
    question('O3', '대응을 선택하지 않으신 이유가 무엇인가요?', when='explainedOnly'),
    question('O_keep', '해당 선택지를 고르신 이유가 무엇인가요?', when='maintained'),
    question('O4a', '해당 대응을 선택하신 이유가 무엇인가요?', when='responded'),
    question('O4c', '선택하기 전에 차량이 어떻게 행동할 것이라고 예상하셨나요?', when='responded'),
    question('O4_actual', '차량의 실제 대응은 예상하셨던 것과 어떻게 달랐나요?', when='responded'),
    question('O4_other', '제시된 선택지 외에 원하셨던 대응이 있었나요?', when='responded'),
    question('O_info_help', '차량이 제공한 정보 중 도움이 되었던 정보가 있었나요?'),
    question('O_info_more', '추가로 알고 싶었던 정보가 있었나요?'),
    question('O7', 'AI 안내가 없었던 이전 주행과 비교했을 때 어떠셨나요?', when='offFirst')]

CLOSING = [question('C'+str(i+1), label) for i, label in enumerate([
    '두 주행 상황에서 느끼셨던 감정은 어떻게 달랐나요?',
    '두 주행 상황에서 알고 싶었던 정보는 어떻게 달랐나요?',
    '두 주행 상황에서 차량에 요청하고 싶었던 행동은 어떻게 달랐나요?',
    '어떤 상황에서 차량의 판단을 확인하고 싶고, 어떤 상황에서 직접 대응을 선택하고 싶으신가요?',
    '제공된 대응 선택지 중 불필요하거나 부족하다고 느끼신 것이 있었나요?',
    '실제 로보택시를 이용한다면 추가로 제공되었으면 하는 정보나 기능이 있나요?'])]

FINAL = [scale('F'+str(i+1), label, '전혀 그렇지 않다', '매우 그렇다',
               mid_label='그렇지도, 그렇지 않지도 않다') for i, label in enumerate([
    '인터페이스를 통해 차량이 처한 주행 상황을 쉽게 이해할 수 있었다.',
    '차량의 판단 이유와 대응 계획에 대한 정보가 충분했다.',
    '차량이 어떤 행동을 취하고 있는지 명확하게 알 수 있었다.',
    '제공된 정보를 바탕으로 원하는 대응을 쉽게 선택할 수 있었다.',
    '차량의 대응 과정에 내가 관여하고 있다는 느낌을 받았다.',
    '인터페이스를 사용한 후 주행 상황에 대한 불안감이 감소했다.',
    '인터페이스를 사용하면서 자율주행 차량의 판단과 대응을 신뢰할 수 있었다.',
    '전반적으로 인터페이스의 사용 경험에 만족했다.',
    '제공된 대응 선택지 중 내가 원하던 대응이 있었다.'])]

CURRENT = {key: dict(version=VERSION, questions=value) for key, value in
           [('off', OFF), ('on', ON), ('retrospective', CLOSING), ('final', FINAL)]}
