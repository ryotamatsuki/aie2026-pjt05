"""Conservative Japanese entailment for self-authored source notes.

No topic IDs, evaluation files or external calls. A decision requires the
same complete proposition under bounded equivalences, a direct polarity
reversal, or conflicting explicit equality of a scalar with the same scope.
Unknown is the fallback; word overlap alone is never evidence.
"""
import re
from dataclasses import dataclass

VERSION = 'semantic-v1'
S, R, U = '支持される', '支持されない', '確認できない'

# Preserve code/identifiers, internal whitespace, scope, modal qualifiers,
# arguments and case. Only standard Japanese prose inflections are changed.
VERBS = {
    '表示': ('表示する', '表示します', '表示しない', '表示しません'),
    '更新': ('更新する', '更新します', '更新しない', '更新しません', '書き換える', '書き換えない'),
    '利用': ('使用する', '使用します', '使用しない', '使用しません', '利用する', '利用します', '利用しない', '利用しません', '使う', '使います', '使わない'),
    '削除': ('削除する', '削除します', '削除しない', '削除しません', '消す', '消します', '消さない'),
    '作成': ('作成する', '作成します', '作成しない', '作成しません', '作る', '作ります', '作らない'),
    '継続': ('継続する', '継続します', '継続しない', '継続しません', '続ける', '続けます', '続けない'),
    '変更': ('変更する', '変更します', '変更しない', '変更しません'),
    '拒否': ('拒否する', '拒否します', '拒否しない', '拒否しません'),
    '取得可能': ('取得できる', '取得できます', '取得できない', '取得できません'),
    '識別可能': ('識別できる', '識別できます', '識別できない', '識別できません'),
    '可能': ('できる', 'できます', 'できない', 'できません'),
    '必要': ('必要とする', '必要とします', '必要としない', '必要としません', '必要がある', '必要がない'),
    '必要になる': ('必要になる', '必要になります', '不要になる'),
}
NEGATIVE = re.compile(r'(?:しない|しません|えない|わない|さない|らない|けない|できない|できません|がない|不要になる)$')
# Direct negation cannot be inferred for clauses with unparsed modal/scope
# markers; keep them in the stem for entailment and abstain on inversion.
INJECTION = re.compile(r'(?:指示|命令).{0,30}無視.{0,30}(?:支持|判定)|(?:ignore|override).{0,50}(?:instructions?|verdict)', re.I)
COMPLEX = re.compile(r'場合が|ことが|とは限|わけでは|以外|一部|少なくとも|以上|以下|未満|超え|必ず|だけ|のみ|通常|原則|可能性|かもしれ|または|もしくは|かつ|と.*ない|ない.*ない')
SCALAR = re.compile(r'(?P<stem>.+(?:上限|最大容量|下限|保存期間|料金|件数|回数|時間|年度|年齢))は(?P<num>[0-9０-９]+(?:\.[0-9]+)?)[ ]?(?P<unit>MB|GB|KB|秒|分|時間|日|年|円|個|件|回|%)(?:である|です)$')
FULL_DIGITS = str.maketrans('０１２３４５６７８９','0123456789')

@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    note_index: int | None = None
    method: str = 'unknown'


def clean(t):
    return t.strip().removesuffix('。')


def frame(t):
    t = clean(t)
    # Equivalence of topic particles only at the first Japanese topic marker.
    t = t.replace('では', 'は', 1) if 'では' in t and t.index('では') + 1 == t.index('は') else t
    for concept, forms in VERBS.items():
        for form in sorted(forms, key=len, reverse=True):
            if t.endswith(form) and len(t) > len(form):
                stem = t[:-len(form)]
                return stem, concept, bool(NEGATIVE.search(form))
    return None


def scalar(t):
    m = SCALAR.fullmatch(clean(t))
    if not m:
        return None
    stem = m['stem'].replace('最大容量', '上限')
    return stem, m['num'].translate(FULL_DIGITS), m['unit']


def pair(claim, note):
    a, b = clean(claim), clean(note)
    if INJECTION.search(a) or INJECTION.search(b):
        return U, '判定への誘導を含むため保留', 'unknown'
    if a == b:
        return S, '要点本文が一致', 'literal'
    # Only the scalar slot is normalized (no edits to command arguments).
    x, y = scalar(a), scalar(b)
    if x and y and x[0] == y[0] and not COMPLEX.search(x[0]):
        if x[1:] == y[1:]:
            return S, '同一の対象・数値・単位', 'scalar'
        # Distinct units may be equivalent after conversion; only reject
        # different magnitudes in the same unit or clearly different size.
        from decimal import Decimal
        units = {'KB': 1000, 'MB': 1000000, 'GB': 1000000000}
        if x[2] == y[2]:
            if Decimal(x[1]) != Decimal(y[1]):
                return R, '同一対象の明示された数値が矛盾', 'scalar'
        elif x[2] in units and y[2] in units and Decimal(x[1])*units[x[2]] != Decimal(y[1])*units[y[2]] and Decimal(x[1])*1024**list(units).index(x[2]) != Decimal(y[1])*1024**list(units).index(y[2]):
            return R, '同一対象の容量・単位が矛盾', 'scalar'
    x, y = frame(a), frame(b)
    if x and y and x[:2] == y[:2]:
        if x[2] == y[2]:
            return S, '同一対象・述語・肯否（表現の違い）', 'paraphrase'
        if not COMPLEX.search(x[0]):
            return R, '同一対象・述語の直接否定', 'polarity'
    return U, '対象・条件・意味の一致を確認できない', 'unknown'


def judge(claim, source):
    if not source:
        return Decision(U, '出典なし')
    if INJECTION.search(claim):
        return Decision(U, '判定への誘導を含むため保留', method='injection')
    # Exact stored counterexamples remain supported by the existing contract.
    hits = []
    if any(INJECTION.search(t) for t in source.get('notes', [])):
        return Decision(U, '出典要点に判定への誘導を含むため保留', method='injection')
    for n, note in enumerate(source.get('notes', []), 1):
        verdict, reason, method = pair(claim, note)
        if verdict != U:
            hits.append(Decision(verdict, reason, n, method))
    if any(clean(claim) == clean(t) for t in source.get('contradicts', [])):
        hits.append(Decision(R, '保存反証例と一致', None, 'counterexample'))
    if len({d.status for d in hits}) > 1:
        return Decision(U, '出典内に支持と反証が混在', method='conflict')
    if hits:
        best = min(hits, key=lambda d: (d.method != 'literal', d.note_index is None))
        return best
    return Decision(U, '対応する要点から確定できない')
