import test from 'node:test';
import assert from 'node:assert/strict';
import {attentionBasis} from '../../../insurance/attention.mjs';
test('entity transport audit timestamps and actors are not business evidence; version and data remain binding',()=>{
 const db={entities:[{id:'entity-test',version:1,archived:false,data:{legal_name:'Synthetic Company'}}]};
 const expected=attentionBasis(db,'entity-test');
 Object.assign(db.entities[0],{created_at:'2026-01-01T00:00:00.123Z',updated_at:'2026-01-01T00:00:00.123456+00:00',created_by:null,updated_by:'synthetic-actor'});
 assert.deepEqual(attentionBasis(db,'entity-test'),expected);
 db.entities[0].version++;assert.notDeepEqual(attentionBasis(db,'entity-test'),expected);
 db.entities[0].version--;db.entities[0].data.legal_name='Changed Company';assert.notDeepEqual(attentionBasis(db,'entity-test'),expected);
});
