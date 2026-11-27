package app.lifeledger;

import java.util.*;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.*;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.bind.MissingRequestHeaderException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.slf4j.MDC;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

@RestControllerAdvice
class Api {
    static class Failure extends RuntimeException {
        final int status;
        final String code;
        Failure(int status,String code,String message){super(message);this.status=status;this.code=code;}
    }
    static Failure invalid(String message){return new Failure(422,"VALIDATION_ERROR",message);}
    static Failure missing(){return new Failure(404,"NOT_FOUND","Record unavailable.");}
    static Failure unauthenticated(){return new Failure(401,"UNAUTHENTICATED","Please sign in again.");}
    static Failure conflict(String code,String message){return new Failure(409,code,message);}
    static UUID owner(){return UUID.fromString(((Jwt)SecurityContextHolder.getContext().getAuthentication().getPrincipal()).getSubject());}
    static Map<String,Object> data(Object value){return Map.of("data",value);}
    static Map<String,Object> error(String code,String message){return Map.of("error",Map.of("code",code,"message",message,"details",List.of(),"requestId",Objects.toString(MDC.get("requestId"),UUID.randomUUID().toString())));}
    @ExceptionHandler(Failure.class)
    ResponseEntity<?> failure(Failure ex){return ResponseEntity.status(ex.status).body(error(ex.code,ex.getMessage()));}
    @ExceptionHandler({HttpMessageNotReadableException.class,MissingRequestHeaderException.class,MissingServletRequestParameterException.class,MethodArgumentTypeMismatchException.class})
    ResponseEntity<?> malformed(Exception ex){return ResponseEntity.badRequest().body(error("MALFORMED_REQUEST","Check the request fields and format."));}
    @ExceptionHandler(DataIntegrityViolationException.class)
    ResponseEntity<?> constraint(DataIntegrityViolationException ex){return ResponseEntity.status(409).body(error("CONFLICT","The record conflicts with existing data or a database constraint."));}
}
@Component
class Audit {
    private final JdbcTemplate db;
    Audit(JdbcTemplate db){this.db=db;}
    void record(UUID owner,String action,String type,UUID id){
        db.update("insert into audit_logs(owner_user_id,action,entity_type,entity_id,request_id) values(?,?,?,?,?)",owner,action,type,id,UUID.fromString(Objects.toString(MDC.get("requestId"),UUID.randomUUID().toString())));
    }
}
