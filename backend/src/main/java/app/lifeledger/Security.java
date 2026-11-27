package app.lifeledger;

import java.time.*;
import java.util.*;
import java.io.IOException;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import jakarta.servlet.*;
import jakarta.servlet.http.*;
import org.slf4j.MDC;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.crypto.argon2.Argon2PasswordEncoder;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.core.*;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.filter.OncePerRequestFilter;
import com.nimbusds.jose.jwk.source.ImmutableSecret;
import com.fasterxml.jackson.databind.ObjectMapper;

@Configuration
class Security {
    @Bean SecretKey signingKey(@Value("${JWT_SECRET}") String secret){
        byte[] key=Base64.getDecoder().decode(secret);
        if(key.length<32) throw new IllegalArgumentException("JWT_SECRET needs 32 random bytes, base64 encoded.");
        return new SecretKeySpec(key,"HmacSHA256");
    }
    @Bean JwtEncoder encoder(SecretKey key){return new NimbusJwtEncoder(new ImmutableSecret<>(key));}
    @Bean JwtDecoder decoder(SecretKey key,JdbcTemplate db){
        var decoder=NimbusJwtDecoder.withSecretKey(key).macAlgorithm(MacAlgorithm.HS256).build();
        OAuth2TokenValidator<Jwt> session=jwt->{
            UUID owner=UUID.fromString(jwt.getSubject()), sid=UUID.fromString(jwt.getClaimAsString("sid"));
            boolean valid=Boolean.TRUE.equals(db.queryForObject("select exists(select from auth_sessions s join users u on u.id=s.owner_user_id where s.id=? and u.id=? and u.status='active' and s.revoked_at is null and s.expires_at>now())",Boolean.class,sid,owner));
            return valid?OAuth2TokenValidatorResult.success():OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token"));
        };
        decoder.setJwtValidator(new DelegatingOAuth2TokenValidator<>(JwtValidators.createDefaultWithIssuer("lifeledger"),session));
        return decoder;
    }
    @Bean Argon2PasswordEncoder passwordEncoder(){return Argon2PasswordEncoder.defaultsForSpringSecurity_v5_8();}
    @Bean SecurityFilterChain apiSecurity(HttpSecurity http,ObjectMapper json) throws Exception {
        return http.csrf(c->c.disable()) // Cookie-authenticated operations use a session-bound CSRF header in Accounts.
          .sessionManagement(c->c.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
          .authorizeHttpRequests(c->c.requestMatchers("/api/v1/auth/register","/api/v1/auth/login","/api/v1/auth/refresh","/api/v1/auth/forgot-password","/api/v1/auth/reset-password","/api/v1/health","/error").permitAll().requestMatchers("/api/**").authenticated().anyRequest().permitAll())
          .oauth2ResourceServer(c->c.jwt(j->{}).authenticationEntryPoint((req,res,e)->{
              res.setStatus(401);res.setContentType("application/json");json.writeValue(res.getOutputStream(),Api.error("UNAUTHENTICATED","Sign in to access this resource."));
          })).build();
    }
    @Bean OncePerRequestFilter requestContext(ObjectMapper json){
        return new OncePerRequestFilter(){
            private final Map<String,Integer> attempts=new LinkedHashMap<>();
            private long window=0;
            private synchronized boolean limited(String address){
                long now=System.currentTimeMillis()/60000;
                if(now!=window){attempts.clear();window=now;}
                return attempts.size()>=10000 && !attempts.containsKey(address) || attempts.merge(address,1,Integer::sum)>40;
            }
            protected void doFilterInternal(HttpServletRequest req,HttpServletResponse res,FilterChain chain) throws ServletException,IOException {
                try(var ignored=MDC.putCloseable("requestId",UUID.randomUUID().toString())){
                    res.setHeader("X-Request-Id",MDC.get("requestId"));
                    if(req.getRequestURI().startsWith("/api/v1/auth/") && req.getMethod().equals("POST") && limited(req.getRemoteAddr())){
                        res.setStatus(429);res.setHeader("Retry-After","60");res.setContentType("application/json");json.writeValue(res.getOutputStream(),Api.error("RATE_LIMITED","Try again in a minute."));return;
                    }
                    chain.doFilter(req,res);
                }
            }
        };
    }
}
