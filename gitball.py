import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


def load_matches(document, source_zone):
    for row in document['matches']:
        score = row.get('score')
        score = score.get('ft') if isinstance(score, dict) else score
        if not (isinstance(score, list) and len(score) == 2 and
                all(type(n) is int and n >= 0 for n in score)):
            score = None
        day = date.fromisoformat(row['date'])
        kickoff = (datetime.fromisoformat(row['date'] + 'T' + row['time'])
                   .replace(tzinfo=source_zone).astimezone(timezone.utc)
                   if row.get('time') else None)
        yield day, kickoff, row['team1'], row['team2'], score


ALIASES = {'man utd':'manchester united', 'man united':'manchester united',
           'man city':'manchester city', 'spurs':'tottenham hotspur',
           'wolves':'wolverhampton wanderers'}
WORD = re.compile(r"[a-z0-9]+")
LIVE_QUERY = re.compile(r"\b(?:live|now|currently)\b")
LIVE_LEADER = re.compile(r"^(?:abeg )?who (?:dey win|is winning|s winning|(?:is |s )?ahead)\b")
NEXT_TEAM = re.compile(
    r"(?:when (?:is|are) (.+?) (?:playing(?: next)?|next playing)|"
    r"when (.+?) dey play(?: next)?|when (?:does|do) (.+?) play next)(?: please)?"
)


def unscored_kickoff_status(kickoff, now):
    return 'scheduled snapshot' if kickoff > now else 'kickoff passed; result unconfirmed'


def reply(query, matches, now, viewer_zone, source_label, *, source_zone=timezone.utc):
    q = ' '.join(WORD.findall(query.casefold()))
    if re.search(r'\bwhere .*?watch\b|\b(?:goalscorer|goalscorers|lineups?|injuries|odds|standings|compare|scored|score first|assists?|red cards?|yellow cards?)\b', q):
        return 'That statistic or broadcast lookup is not supported by this snapshot.'
    if LIVE_QUERY.search(q) or LIVE_LEADER.match(q):
        return 'Live scores are unavailable: no live feed is configured.'
    target = now.astimezone(viewer_zone).date()
    if 'yesterday' in q:
        target -= timedelta(days=1)
    elif 'tomorrow' in q:
        target += timedelta(days=1)
    elif m := re.search(r'\b(\d{4}) (\d{2}) (\d{2})\b', q):
        try:
            target = date(*map(int, m.groups()))
        except ValueError:
            return 'That date is invalid. Use YYYY-MM-DD.'
    tonight = 'tonight' in q
    window = re.search(r'\bnext (?:the )?(\d+|an?|one|two|three) (minutes?|hours?)\b', q)
    if window:
        value, unit = window.groups()
        n = int(value) if value.isdecimal() else {'a':1,'an':1,'one':1,'two':2,'three':3}[value]
        if not 1 <= n <= (24 if unit.startswith('hour') else 1440):
            return 'Choose a window between 1 minute and 24 hours.'
        end = now + timedelta(minutes=n * (60 if unit.startswith('hour') else 1))
    elif 'next hour' in q:
        window, end = True, now + timedelta(hours=1)
    for word, expansion in ALIASES.items():
        q = re.sub(r'\b' + word + r'\b', expansion, q)
    clubs = {club for _, _, a, b, _ in matches for club in (a, b)}
    next_team = NEXT_TEAM.fullmatch(q.removeprefix('abeg '))
    team_name = next((part for part in next_team.groups() if part), None) if next_team else None
    matched = set()
    for club in clubs:
        tokens = WORD.findall(club.casefold())
        names = {' '.join(tokens), ' '.join(t for t in tokens if t not in {'fc', 'afc'})}
        if (team_name in names if next_team else
                any(name and re.search(r'\b' + re.escape(name) + r'\b', q) for name in names)):
            matched.add(club)
    if next_team:
        if not matched:
            return 'The requested team is not recognized in this snapshot.'
        if len(matched) != 1:
            return 'More than one team matches that name. Try its full name.'
        candidate = [(day, kickoff, a, b, score) for day, kickoff, a, b, score in matches
                     if matched.intersection((a, b))]
        played = {(kickoff, a, b) for _, kickoff, a, b, score in candidate if score is not None}
        timed = {(day, kickoff, a, b) for day, kickoff, a, b, score in candidate
                 if kickoff is not None and kickoff > now and score is None
                 and (kickoff, a, b) not in played}
        resolved = {(day, a, b) for day, kickoff, a, b, score in candidate
                    if kickoff is not None or score is not None}
        # With no kickoff, this is a source-calendar date, not a WAT instant.
        # Use the configured source's local calendar for elapsed-day filtering.
        min_source_day = now.astimezone(source_zone).date()
        unknown = {(day, a, b) for day, kickoff, a, b, score in candidate
                   if kickoff is None and score is None and day >= min_source_day
                   and (day, a, b) not in resolved}
        lines = []
        if timed:
            earliest = min(kickoff for _, kickoff, _, _ in timed)
            earliest_matches = sorted({(a, b) for _, kickoff, a, b in timed if kickoff == earliest})
            boundary = max(day for day, kickoff, _, _ in timed if kickoff == earliest)
            unknown = {(day, a, b) for day, a, b in unknown if day <= boundary}
            if unknown:
                lines.append('First known kickoff; another fixture may come first:')
            elif len(earliest_matches) > 1:
                lines.append('Multiple matching fixtures share the earliest time:')
            stamp = earliest.astimezone(viewer_zone).strftime('%Y-%m-%d %H:%M %Z')
            lines.extend(f'{stamp} · {a} vs {b} (scheduled snapshot)' for a, b in earliest_matches[:4])
            if len(earliest_matches) > 4:
                lines.append(f'+{len(earliest_matches) - 4} more tied fixtures.')
        elif not unknown:
            lines.append('No upcoming fixture with a known kickoff for that team in this snapshot.')
        else:
            lines.append('No confirmed kickoff time. Fixture dates in this snapshot:')
        if unknown:
            lines.extend(f'{day} · {a} vs {b} (time unknown; source date)'
                         for day, a, b in sorted(unknown)[:4])
            if len(unknown) > 4:
                lines.append(f'+{len(unknown) - 4} more fixtures with unknown kickoff times.')
        return '\n'.join(lines) + f'\nSource: {source_label} (snapshot, not live).'
    if not matched and re.search(r'\b(?:fixtures?|results|matches|games) for\b', q):
        return 'The requested team is not recognized in this snapshot.'
    if not matched and not re.search(r'\b(who|fixture|fixtures|matches|games|results|scores|schedule)\b', q):
        return 'Try “Who dey play today?” or “What was the Arsenal result yesterday?”'
    # Date-only rows stay on the source calendar, not the viewer's clock.
    source_today = now.astimezone(source_zone).date()
    results_only = bool(re.search(r'\bresults?\b', q))
    outcomes = []
    missing = 0
    for day, kickoff, a, b, score in matches:
        if matched and not matched.intersection((a,b)):
            continue
        if score is None and results_only:
            continue
        if score is not None and (kickoff > now if kickoff else day > source_today):
            continue
        if tonight and (kickoff is None or score is not None or
                        kickoff.astimezone(viewer_zone).hour < 18 or kickoff < now):
            continue
        if window:
            if kickoff is None:
                missing += 1
                continue
            if score is not None or not now <= kickoff < end:
                continue
        elif (kickoff.astimezone(viewer_zone).date() if kickoff else day) != target:
            continue
        if score is not None:
            line = f'{a} {score[0]}–{score[1]} {b} (FT)'
        else:
            stamp = kickoff.astimezone(viewer_zone).strftime('%H:%M %Z') if kickoff else 'time unknown; source date'
            status = unscored_kickoff_status(kickoff, now) if kickoff else 'scheduled snapshot'
            line = f'{stamp} · {a} vs {b} ({status})'
        outcomes.append(line)
    result = '\n'.join(outcomes[:12]) or 'No matching fixtures or results in this snapshot.'
    if len(outcomes) > 12:
        result += f'\n+{len(outcomes)-12} more matches.'
    if window and missing:
        result += '\nUndated kickoff times cannot be included in time windows.'
    return f'{result}\nSource: {source_label} (snapshot, not live).'


def whatsapp_text(event):
    # Canonical fixture envelope, not a raw WhatsApp connection.
    if event.get('from_bot') is not False or event.get('scope') not in ('direct', 'group'):
        return None
    if event['scope'] == 'group' and event.get('addressed') is not True:
        return None
    body = event.get('text')
    return body if isinstance(body, str) and 0 < len(body) <= 1000 else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--source-zone', default='Europe/London')
    parser.add_argument('--timezone', default='Africa/Lagos')
    parser.add_argument('--now', help='ISO 8601 aware clock for replay')
    parser.add_argument('--source', default='local fixture file')
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--ask')
    inputs.add_argument('--whatsapp-fixture', type=Path)
    args = parser.parse_args()
    if args.now:
        now = datetime.fromisoformat(args.now)
        if now.tzinfo is None:
            parser.error('--now must include a UTC offset')
    else:
        now = datetime.now(timezone.utc)
    query = args.ask if args.ask is not None else whatsapp_text(json.loads(args.whatsapp_fixture.read_text(encoding='utf-8')))
    if query:
        data = json.loads(args.data.read_text(encoding='utf-8'))
        source_zone = ZoneInfo(args.source_zone)
        matches = tuple(load_matches(data, source_zone))
        print(reply(query, matches, now, ZoneInfo(args.timezone), args.source, source_zone=source_zone))


if __name__ == '__main__':
    main()
