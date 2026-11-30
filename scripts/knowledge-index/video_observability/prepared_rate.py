"""Validate native Mac-supply closure windows without borrowing ready clocks."""
import math
from typing import Callable


def load(value: dict | None, clock: Callable[[],float]) -> dict:
    """Unknown/partial coverage remains a typed nonnumeric rate observation."""
    if value is None:return {'reason':'not_provided'}
    try:
        if value['schema']!='native-prepared-source-flow-v1':raise ValueError('prepared_schema')
        captured=clock()
        observed,start,end,span,coverage_start=(value[k] for k in ('observed','window_start','window_end','window_seconds','coverage_started'))
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (observed,start,end,span,coverage_start)):
            raise ValueError('prepared_clock')
        if not (0<=coverage_start<=observed<=captured and 0<=start<end and end==observed and span==300 and math.isclose(end-start,300,abs_tol=1e-5)):
            raise ValueError('prepared_window')
        counts={key:value[key] for key in ('observed_qualifying_sources','ambiguous_closures','excluded_closures')}
        if any(type(v) is not int or v<0 for v in counts.values()):raise ValueError('prepared_count')
        coverage=value['coverage'];state=value['state'];reasons=value['reasons']
        if coverage not in ('complete','partial','unknown') or state not in ('known','unknown') or not isinstance(reasons,list) or any(not isinstance(reason,str) or not reason for reason in reasons):
            raise ValueError('prepared_state')
        known=state=='known'
        if known:
            count=value['prepared_sources'];rate=value['prepared_sources_per_minute']
            if (coverage!='complete' or coverage_start>start or reasons or counts['ambiguous_closures']
                    or type(count) is not int or count<0 or count!=counts['observed_qualifying_sources']
                    or type(rate) not in (int,float) or not math.isfinite(rate) or rate<0
                    or not math.isclose(rate,count/5,rel_tol=1e-9,abs_tol=1e-9)):
                raise ValueError('prepared_rate')
        elif not reasons or value['prepared_sources'] is not None or value['prepared_sources_per_minute'] is not None:
            raise ValueError('prepared_unknown_numeric')
        phase='prepared_source_known' if known else ('prepared_source_partial' if coverage=='partial' else 'prepared_source_uncertain')
        fresh=captured-observed<=30
        result={'observed':observed,'captured':captured,'reason':'fresh' if fresh else 'stale','state':phase,
                'items':{**counts,'window_seconds':300} if fresh else {}}
        if fresh and known:result['rates']={'sources':rate/60}
        return result
    except (KeyError,ValueError,TypeError,AttributeError):return {'reason':'invalid'}
