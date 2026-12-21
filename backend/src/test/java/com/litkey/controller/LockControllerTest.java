package com.litkey.controller;

import com.litkey.domain.JobStatus;
import com.litkey.domain.LockJob;
import com.litkey.exception.JobNotFoundException;
import com.litkey.service.LockService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.test.web.servlet.MockMvc;

import static org.mockito.BDDMockito.given;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** 컨트롤러 슬라이스 테스트. 서비스는 가짜(mock)라 엔진·DB 없이 돈다. */
@WebMvcTest(LockController.class)
class LockControllerTest {

    @Autowired
    MockMvc mvc;

    @MockBean
    LockService service;

    @Test
    void 작업_상태_조회() throws Exception {
        LockJob job = new LockJob("forward");
        job.markDone("공개 문장", 33.4, "bG9ja2Vk", "v1-abc-0000");
        given(service.getJob(1L)).willReturn(job);

        mvc.perform(get("/api/jobs/1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("DONE"))
                .andExpect(jsonPath("$.publicSentence").value("공개 문장"));
    }

    @Test
    void 없는_작업은_404() throws Exception {
        given(service.getJob(999L)).willThrow(new JobNotFoundException(999L));

        mvc.perform(get("/api/jobs/999"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.status").value(404));
    }
}
