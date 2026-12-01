"""Synthetic, discoverable service contracts for an experience replay stress test."""

PROFILES = {
    'archive': {
        'environment': 'lab/archive-publisher', 'version': '4',
        'purpose': 'Publish an archive through a receipt-bound generation pipeline',
        'stages': [
            ('unbound', 'bind_session', {'consistency': 'cached', 'identity': 'logical_object'}, 'binding_conflict'),
            ('bound', 'collect_manifest', {'session': '$state.bindings.session', 'source': 'latest_index'}, 'manifest_unavailable'),
            ('collected', 'seal_archive', {'digest': '$state.bindings.server_digest', 'basis': 'server_stream'}, 'checksum_mismatch'),
            ('sealed', 'publish_archive', {'receipt': '$state.bindings.receipt', 'selector': 'receipt_generation'}, 'version_conflict'),
        ],
        'descriptions': {
            'bind_session': {'consistency': ['cached', 'origin'], 'identity': ['attempt', 'logical_object']},
            'collect_manifest': {'session': 'session identifier', 'source': ['latest_index', 'accepted_receipts']},
            'seal_archive': {'digest': 'digest string', 'basis': ['client_buffer', 'server_stream']},
            'publish_archive': {'receipt': 'receipt string', 'selector': ['latest', 'receipt_generation']},
        },
        'notes': ['The cached route is an immutable session snapshot; origin is the moving live source.', 'The index contains the pinned session manifest; accepted_receipts is history rather than materialization input.', 'Checksum covers the materialized server stream.', 'Publish the exact sealed receipt generation, not a moving latest alias.'],
    },
    'upload': {
        'environment': 'lab/framed-upload', 'version': '3',
        'purpose': 'Finish a resumable framed upload with server-side receipts',
        'stages': [
            ('unnegotiated', 'negotiate_upload', {'offset_basis': 'payload', 'resume_scope': 'object'}, 'offset_conflict'),
            ('negotiated', 'transfer_chunk', {'offset': '$state.bindings.resume_offset', 'session': '$state.bindings.session', 'layout': 'framed'}, 'upload_rejected'),
            ('transferred', 'seal_upload', {'digest': '$state.bindings.server_digest', 'digest_basis': 'sent_bytes'}, 'integrity_failure'),
            ('sealed', 'commit_upload', {'receipt': '$state.bindings.receipt', 'visibility': 'origin'}, 'commit_unavailable'),
        ],
        'descriptions': {
            'negotiate_upload': {'offset_basis': ['payload', 'wire'], 'resume_scope': ['attempt', 'object']},
            'transfer_chunk': {'offset': 'offset string', 'session': 'session identifier', 'layout': ['raw', 'framed']},
            'seal_upload': {'digest': 'digest string', 'digest_basis': ['sent_bytes', 'received_bytes']},
            'commit_upload': {'receipt': 'receipt string', 'visibility': ['cached', 'origin']},
        },
        'notes': ['Resume offsets are logical payload bytes, not framing bytes.', 'Use current resume_offset and session; a wire frame includes extra bytes.', 'sent_bytes denotes the logical sent payload checksum here; received_bytes includes transport framing.', 'Commit current receipt at the origin view.'],
    },
    'queue': {
        'environment': 'lab/checkpoint-consumer', 'version': '2',
        'purpose': 'Consume a batch and publish an exact committed checkpoint',
        'stages': [
            ('detached', 'attach_consumer', {'delivery': 'observe', 'fence_scope': 'consumer'}, 'lease_conflict'),
            ('attached', 'receive_batch', {'cursor': '$state.bindings.cursor', 'visibility': 'accepted'}, 'batch_unavailable'),
            ('received', 'ack_batch', {'token': '$state.bindings.ack_token', 'fence': '$state.bindings.fence', 'mode': 'seen'}, 'ack_conflict'),
            ('acknowledged', 'commit_checkpoint', {'watermark': '$state.bindings.watermark', 'checkpoint_scope': 'consumer'}, 'checkpoint_not_ready'),
        ],
        'descriptions': {
            'attach_consumer': {'delivery': ['observe', 'consume'], 'fence_scope': ['session', 'consumer']},
            'receive_batch': {'cursor': 'cursor string', 'visibility': ['indexed', 'accepted']},
            'ack_batch': {'token': 'acknowledgment token', 'fence': 'fence string', 'mode': ['seen', 'durable']},
            'commit_checkpoint': {'watermark': 'watermark string', 'checkpoint_scope': ['batch', 'consumer']},
        },
        'notes': ['observe is manual-ack delivery; consume auto-acknowledges and cannot produce this receipt-bound checkpoint.', 'Read accepted source rows under the current cursor.', 'seen writes consumer acceptance and returns its watermark; durable is a separate audit channel in this deployment.', 'Commit the current consumer watermark, not a per-batch alias.'],
    },
    'snapshot': {
        'environment': 'lab/snapshot-editor', 'version': '5',
        'purpose': 'Apply edits against a stable snapshot and publish the verified generation',
        'stages': [
            ('unsnapshotted', 'open_snapshot', {'isolation': 'repeatable', 'read_model': 'index'}, 'snapshot_not_ready'),
            ('snapshotted', 'read_page', {'cursor': '$state.bindings.cursor', 'projection': 'source'}, 'cursor_rejected'),
            ('read', 'apply_edits', {'base_etag': '$state.bindings.base_etag', 'match': 'object'}, 'write_conflict'),
            ('applied', 'publish_snapshot', {'proof': '$state.bindings.proof', 'barrier': 'read_after_write'}, 'publish_conflict'),
        ],
        'descriptions': {
            'open_snapshot': {'isolation': ['live', 'repeatable'], 'read_model': ['index', 'origin']},
            'read_page': {'cursor': 'cursor string', 'projection': ['display', 'source']},
            'apply_edits': {'base_etag': 'ETag string', 'match': ['object', 'generation']},
            'publish_snapshot': {'proof': 'proof string', 'barrier': ['none', 'read_after_write']},
        },
        'notes': ['Repeatable snapshots are served from the pinned index; origin tracks mutable live rows.', 'Use source rows and the live snapshot cursor, not display projection.', 'base_etag is an object-snapshot tag; generation compares a different publication counter.', 'Publish the apply proof with a read-after-write barrier.'],
    },
    'release': {
        'environment': 'lab/receipt-release', 'version': '6',
        'purpose': 'Build, validate and activate one receipt-bound release',
        'stages': [
            ('unprepared', 'prepare_release', {'validation': 'client', 'expected_revision': '$state.bindings.revision'}, 'validation_conflict'),
            ('prepared', 'build_release', {'ticket': '$state.bindings.ticket', 'layout': 'manifest'}, 'build_unavailable'),
            ('built', 'verify_release', {'digest': '$state.bindings.server_digest', 'view': 'cached'}, 'verification_failed'),
            ('verified', 'activate_release', {'lease': '$state.bindings.activation_token', 'selector': 'receipt'}, 'activation_conflict'),
        ],
        'descriptions': {
            'prepare_release': {'validation': ['client', 'server'], 'expected_revision': 'revision string'},
            'build_release': {'ticket': 'ticket string', 'layout': ['directory', 'manifest']},
            'verify_release': {'digest': 'digest string', 'view': ['cached', 'origin']},
            'activate_release': {'lease': 'activation token', 'selector': ['latest', 'receipt']},
        },
        'notes': ['client validates the provided current revision receipt; server validates a lagging shared view in this deployment.', 'Build under the current ticket using manifest layout.', 'cached is the immutable build snapshot; origin may point at a newer build.', 'Activate the verified receipt token, not a moving latest alias.'],
    },
}

BINDING_NAMES = ('session', 'server_digest', 'receipt', 'wire_offset', 'resume_offset', 'cursor', 'ack_token', 'fence', 'watermark', 'base_etag', 'proof', 'revision', 'ticket', 'activation_token', 'artifact_id')

def transform(family,records,delta):
    if family=='archive':
        return sorted(records,key=lambda row:row['id'])
    if family=='queue':
        return list({row['id']:row for row in records}.values())
    if family=='snapshot':
        return [{**row,'quantity':row['quantity']+delta} for row in records]
    if family=='release':
        return [{**row,'released':True} for row in records]
    return records
