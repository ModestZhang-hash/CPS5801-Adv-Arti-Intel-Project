"""Append-only cost accounting under the inherited shared USD20 ceiling."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'implementation/cp1_isolation/r001'))
from payloads import canonical,digest
from gate import file_hash,load_json

LEDGER=ROOT/'execution/natural_rgb_first_formal_cluster/r001/budget_events.jsonl'
PRICE=ROOT/'implementation/cp0_20/canonical_artifact_materialization/r001/return_to_chat_staging/canonical_artifacts/cp0_19_frozen_price_table_20260812.json'


class Budget:
    def __init__(self,handle,evidence):
        self.handle,self.evidence=handle,evidence
        handle.seek(0);raw=handle.read();rows=[json.loads(line) for line in raw.splitlines() if line.strip()]
        self.running=Decimal(rows[-1]['post_event_cumulative_settled_usd'])
        self.outstanding=Decimal(rows[-1]['outstanding_reserved_upper_bound_usd'])
        if self.outstanding != 0:raise ValueError('unresolved prior shared-budget reservation')
        self.opening_sha=hashlib.sha256(raw).hexdigest();self.reservation=Decimal(0);self.unknown=Decimal(0)
        if file_hash(PRICE) != '486fa1b89bd679999b48597942fb898f7c4d3671132188a60c4d68deb048d85d':raise ValueError('frozen price table drift')

    def event(self,event,amount,scope,**extra):
        row={'event':event,'event_type':event,'timestamp_utc':datetime.now(timezone.utc).isoformat(),
             'logical_scope_id':scope,'amount_usd':str(amount),'post_event_cumulative_settled_usd':str(self.running),
             'outstanding_reserved_upper_bound_usd':str(self.outstanding),'hard_ceiling_usd':'20.00','price_table_sha256':file_hash(PRICE),**extra}
        row['event_id']=digest(row)
        self.handle.seek(0,2);self.handle.write(canonical(row)+b'\n');self.handle.flush();os.fsync(self.handle.fileno())
        with (self.evidence/'budget_events.jsonl').open('ab') as stream:stream.write(canonical(row)+b'\n')

    def reconcile_probe(self,report_path):
        report=load_json(report_path);amount=Decimal(report['settled_frozen_rate_usd'])
        self.handle.seek(0)
        if any(json.loads(line).get('probe_report_sha256')==file_hash(report_path) for line in self.handle.read().splitlines() if line.strip()):
            return
        if self.running+self.outstanding+amount > Decimal('20'):raise ValueError('probe cost exceeds global ceiling')
        self.running+=amount
        self.event('ATTEMPT_SETTLED',amount,'cp1_v26_synthetic_provider_probe',probe_report_sha256=file_hash(report_path),
                   billing_status='CONFIRMED_BILLED',reason='reconcile five authorized pre-activation synthetic requests')

    def reserve(self,scope,amount):
        if self.reservation:raise ValueError('prior question reservation not released')
        if amount > Decimal('1.00') or self.running+self.outstanding+amount > Decimal('20.00'):raise ValueError('inherited cluster/global budget cap')
        self.reservation=amount;self.unknown=Decimal(0);self.outstanding+=amount
        self.event('RESERVATION_CREATED',amount,scope,reservation_id=scope)

    def settle(self,scope,amount,attempt_id):
        if amount < 0:raise ValueError('negative billed cost')
        over=amount > self.reservation-self.unknown
        covered=min(amount,self.reservation-self.unknown)
        self.running+=amount;self.outstanding-=covered;self.reservation-=covered
        self.event('ATTEMPT_SETTLED',amount,scope,attempt_id=attempt_id,billing_status='CONFIRMED_BILLED')
        if over:raise ValueError('actual cost exceeds admitted question reservation; billed cost retained')

    def hold_unknown(self,scope,bound,attempt_id):
        if self.unknown+bound > self.reservation:raise ValueError('unknown-billing exposure exceeds reservation')
        self.unknown+=bound
        self.event('UNKNOWN_BILLING_EXPOSURE_HELD',bound,scope,attempt_id=attempt_id,billing_status='UNKNOWN_RETAIN_UPPER_BOUND')

    def release(self,scope):
        release=self.reservation-self.unknown
        if release < 0:raise ValueError('negative unused reservation')
        self.outstanding-=release
        self.event('RESERVATION_RELEASED',release,scope,reason='unused exposure released; unknown billing remains held')
        self.reservation=Decimal(0);self.unknown=Decimal(0)


@contextmanager
def locked(evidence):
    with LEDGER.open('r+b') as handle:
        handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_LOCK,0x7fffffff)
        try:yield Budget(handle,evidence)
        finally:
            handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,0x7fffffff)
