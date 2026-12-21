package com.litkey.controller;

import com.litkey.domain.LockJob;
import com.litkey.dto.JobCreatedResponse;
import com.litkey.dto.JobStatusResponse;
import com.litkey.dto.ResultResponse;
import com.litkey.dto.RiddleResponse;
import com.litkey.service.LockService;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;

/**
 * 문학 자물쇠 REST API. 프론트엔드(바닐라 JS)가 fetch로 호출한다.
 *   POST /api/lock              파일 잠그기 요청 → 작업 번호
 *   GET  /api/jobs/{id}         작업 상태 조회 (폴링)
 *   GET  /api/jobs/{id}/result  완료 결과 (키·잠긴 파일, 한 번만)
 *   POST /api/unlock            키로 열기 → 평문 파일 다운로드
 *   POST /api/riddle            잠긴 파일의 수수께끼 보기
 */
@RestController
@RequestMapping("/api")
public class LockController {

    private final LockService service;

    public LockController(LockService service) {
        this.service = service;
    }

    @PostMapping("/lock")
    public JobCreatedResponse lock(@RequestParam("file") MultipartFile file,
                                   @RequestParam(value = "mode", required = false) String mode)
            throws IOException {
        if (file.isEmpty()) {
            throw new IllegalArgumentException("잠글 파일이 비어 있어요.");
        }
        Long jobId = service.createJob(mode, file.getBytes());
        return new JobCreatedResponse(jobId, "PENDING");
    }

    @GetMapping("/jobs/{id}")
    public JobStatusResponse status(@PathVariable Long id) {
        LockJob j = service.getJob(id);
        return new JobStatusResponse(
                j.getId(), j.getStatus().name(), j.getPublicSentence(), j.getBits(), j.getErrorMessage());
    }

    @GetMapping("/jobs/{id}/result")
    public ResultResponse result(@PathVariable Long id) {
        return service.takeResult(id);
    }

    @PostMapping("/unlock")
    public ResponseEntity<byte[]> unlock(@RequestParam("file") MultipartFile file,
                                         @RequestParam("key") String key) throws IOException {
        if (file.isEmpty()) {
            throw new IllegalArgumentException("열 파일이 비어 있어요.");
        }
        byte[] out = service.unlock(file.getBytes(), key);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"opened.bin\"")
                .contentType(MediaType.APPLICATION_OCTET_STREAM)
                .body(out);
    }

    @PostMapping("/riddle")
    public RiddleResponse riddle(@RequestParam("file") MultipartFile file) throws IOException {
        if (file.isEmpty()) {
            throw new IllegalArgumentException("파일이 비어 있어요.");
        }
        return new RiddleResponse(service.riddle(file.getBytes()));
    }
}
