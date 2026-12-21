package com.litkey.service;

import com.litkey.domain.LockJob;
import com.litkey.engine.EngineClient;
import com.litkey.engine.dto.EngineLockResponse;
import com.litkey.repository.LockJobRepository;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/**
 * 공개 문장 생성 + 잠그기를 '별도 스레드'에서 한다 (한 문항 ~1분).
 * @Async 는 다른 빈에서 호출해야 동작하므로 LockService와 분리했다.
 */
@Component
public class GenerationWorker {

    private final EngineClient engine;
    private final LockJobRepository repo;

    public GenerationWorker(EngineClient engine, LockJobRepository repo) {
        this.engine = engine;
        this.repo = repo;
    }

    @Async
    @Transactional
    public void generate(Long jobId, String dataB64, String mode) {
        LockJob job = repo.findById(jobId).orElse(null);
        if (job == null) {
            return;
        }
        try {
            EngineLockResponse r = engine.lock(dataB64, mode);
            job.markDone(r.publicSentence(), r.bits(), r.lockedB64(), r.key());
        } catch (Exception e) {
            job.markFailed(e.getMessage());
        }
        repo.save(job);
    }
}
