package com.litkey.service;

import com.litkey.domain.JobStatus;
import com.litkey.domain.LockJob;
import com.litkey.dto.ResultResponse;
import com.litkey.engine.EngineClient;
import com.litkey.exception.JobNotFoundException;
import com.litkey.repository.LockJobRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Base64;

/** 잠금/열기/수수께끼 흐름을 맡는다. 생성자 주입 사용. */
@Service
public class LockService {

    private final LockJobRepository repo;
    private final GenerationWorker worker;
    private final EngineClient engine;

    public LockService(LockJobRepository repo, GenerationWorker worker, EngineClient engine) {
        this.repo = repo;
        this.worker = worker;
        this.engine = engine;
    }

    /**
     * 작업을 만들고(PENDING) 비동기 생성을 건 뒤 작업 번호를 돌려준다.
     * 일부러 @Transactional 을 걸지 않는다: save 가 바로 커밋되어야
     * 비동기 스레드가 그 작업을 찾을 수 있다 (안 그러면 커밋 전이라 못 찾는다).
     */
    public Long createJob(String mode, byte[] fileBytes) {
        LockJob job = repo.save(new LockJob(mode));
        String dataB64 = Base64.getEncoder().encodeToString(fileBytes);
        worker.generate(job.getId(), dataB64, mode);   // 별도 스레드에서 진행
        return job.getId();
    }

    @Transactional(readOnly = true)
    public LockJob getJob(Long id) {
        return repo.findById(id).orElseThrow(() -> new JobNotFoundException(id));
    }

    /** 완료된 작업의 키·잠긴 파일을 한 번만 내려주고 지운다. */
    @Transactional
    public ResultResponse takeResult(Long id) {
        LockJob job = getJob(id);
        if (job.getStatus() != JobStatus.DONE) {
            return new ResultResponse(job.getStatus().name(), null, null, null);
        }
        if (job.getKeyOnce() == null) {
            // 이미 받아간 경우
            return new ResultResponse("TAKEN", null, null, job.getPublicSentence());
        }
        ResultResponse out = new ResultResponse(
                "DONE", job.getKeyOnce(), job.getLockedB64(), job.getPublicSentence());
        job.clearSecrets();
        repo.save(job);
        return out;
    }

    /** 키로 파일을 연다 (빠름, 동기). */
    public byte[] unlock(byte[] lockedBytes, String key) {
        String lockedB64 = Base64.getEncoder().encodeToString(lockedBytes);
        String dataB64 = engine.unlock(lockedB64, key);
        return Base64.getDecoder().decode(dataB64);
    }

    /** 잠긴 파일의 공개 문장만 읽는다. */
    public String riddle(byte[] lockedBytes) {
        String lockedB64 = Base64.getEncoder().encodeToString(lockedBytes);
        return engine.riddle(lockedB64);
    }
}
