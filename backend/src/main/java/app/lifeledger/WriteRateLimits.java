package app.lifeledger;

import java.io.IOException;
import java.time.Clock;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.HandlerInterceptor;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@Configuration
class WriteRateLimits implements WebMvcConfigurer {
    private final ObjectMapper json;
    private final int writes, uploads, questions;

    WriteRateLimits(ObjectMapper json,
            @Value("${RATE_LIMIT_WRITES_PER_MINUTE:120}") int writes,
            @Value("${RATE_LIMIT_DOCUMENTS_PER_MINUTE:30}") int uploads,
            @Value("${RATE_LIMIT_QUESTIONS_PER_MINUTE:20}") int questions){
        if(Math.min(writes,Math.min(uploads,questions))<1)throw new IllegalArgumentException("Rate limits must be positive.");
        this.json=json;this.writes=writes;this.uploads=uploads;this.questions=questions;
    }

    public void addInterceptors(InterceptorRegistry registry){
        // Account access and session revocation remain available after a ledger write limit.
        registry.addInterceptor(limit(writes)).addPathPatterns("/api/v1/**").excludePathPatterns("/api/v1/auth/**");
        registry.addInterceptor(limit(uploads)).addPathPatterns("/api/v1/documents/upload-session",
                "/api/v1/documents/*/complete","/api/v1/documents/*/process");
        registry.addInterceptor(limit(questions)).addPathPatterns("/api/v1/ai/conversations/*/messages");
    }

    private HandlerInterceptor limit(int maximum){
        var window=new MinuteWindow(maximum,Clock.systemUTC());
        return new HandlerInterceptor(){
            public boolean preHandle(HttpServletRequest req,HttpServletResponse res,Object handler) throws IOException{
                if(!Set.of("POST","PUT","PATCH","DELETE").contains(req.getMethod()))return true;
                int retry=window.retryAfter(Api.owner());
                if(retry==0)return true;
                res.setStatus(429);
                res.setHeader("Retry-After",Integer.toString(retry));
                res.setContentType("application/json");
                json.writeValue(res.getOutputStream(),Api.error("RATE_LIMITED","Too many requests. Try again shortly."));
                return false;
            }
        };
    }

    static class MinuteWindow {
        private final int maximum;
        private final Clock clock;
        private final Map<UUID,Integer> counts=new HashMap<>();
        private long minute=-1;
        MinuteWindow(int maximum,Clock clock){this.maximum=maximum;this.clock=clock;}
        synchronized int retryAfter(UUID owner){
            long now=clock.instant().getEpochSecond();
            long current=now/60;
            if(current!=minute){counts.clear();minute=current;}
            int previous=counts.getOrDefault(owner,0);
            if(previous>=maximum)return (int)(60-now%60);
            counts.put(owner,previous+1);
            return 0;
        }
    }
}
