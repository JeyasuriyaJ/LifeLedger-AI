package app.lifeledger;

import java.time.*;
import java.util.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import jakarta.servlet.http.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.crypto.argon2.Argon2PasswordEncoder;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import static app.lifeledger.Api.*;

@RestController
@RequestMapping("/api/v1")
class Accounts {
    final JdbcTemplate db;
    final Argon2PasswordEncoder passwords;
    final JwtEncoder jwt;
    final ObjectProvider<JavaMailSender> mail;
    final SecureRandom rng=new SecureRandom();
    final String dummy;
    @Value("${SMTP_HOST:}") String smtp;
    @Value("${SMTP_FROM:}") String sender;
    @Value("${PUBLIC_ORIGIN:http://localhost:5173}") String origin;
    Accounts(JdbcTemplate db,Argon2PasswordEncoder passwords,JwtEncoder jwt,ObjectProvider<JavaMailSender> mail){
        this.db=db;this.passwords=passwords;this.jwt=jwt;this.mail=mail;dummy=passwords.encode(token());
    }
    record Register(String email,String password,String displayName){}
    record Login(String email,String password){}
    record Email(String email){}
    record Reset(String token,String newPassword){}
    record Name(String displayName){}
    record Zone(String timezone){}
    String token(){byte[] bytes=new byte[32];rng.nextBytes(bytes);return Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);}
    static String hash(String input){
        try{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8)));}
        catch(NoSuchAlgorithmException e){throw new IllegalStateException(e);}
    }
    String email(String value){
        if(value==null||value.length()>254||!value.matches("[^@\\s]+@[^@\\s]+\\.[^@\\s]+"))throw invalid("Enter a valid email address.");
        return value.strip().toLowerCase(Locale.ROOT);
    }
    String password(String value){if(value==null||value.length()<12||value.length()>128)throw invalid("Use a password of 12 to 128 characters.");return value;}
    String name(String value){if(value==null||value.isBlank()||value.length()>100)throw invalid("Enter a display name of up to 100 characters.");return value.strip();}
    Map<String,Object> profile(UUID id){var profile=db.queryForMap("select id,email,display_name as \"displayName\",timezone,status,created_at as \"createdAt\",updated_at as \"updatedAt\" from users where id=?",id);profile.put("supportsCustomPremiumDays",true);return profile;}
    @PostMapping("/auth/register") @Transactional
    ResponseEntity<?> register(@RequestBody Register r){
        UUID id=db.queryForObject("insert into users(email,display_name,password_hash) values(?,?,?) returning id",UUID.class,email(r.email()),name(r.displayName()),passwords.encode(password(r.password())));
        return ResponseEntity.created(java.net.URI.create("/api/v1/users/me")).body(data(profile(id)));
    }
    @PostMapping("/auth/login") @Transactional
    Object login(@RequestBody Login input,HttpServletResponse response){
        var users=db.queryForList("select id,password_hash from users where email=? and status='active'",email(input.email()));
        if(input.password()==null||input.password().length()>128||!passwords.matches(input.password(),users.isEmpty()?dummy:users.getFirst().get("password_hash").toString())||users.isEmpty())throw unauthenticated();
        return session((UUID)users.getFirst().get("id"),null,response);
    }
    void cookie(HttpServletResponse response,String key,String value,boolean http,long seconds){
        response.addHeader("Set-Cookie",ResponseCookie.from(key,value).path(key.equals("ll_refresh")?"/api/v1/auth":"/").secure(true).httpOnly(http).sameSite("Strict").maxAge(seconds).build().toString());
    }
    Object session(UUID user,UUID old,HttpServletResponse response){
        String raw=token();
        UUID sid=db.queryForObject("insert into auth_sessions(owner_user_id,refresh_token_hash,expires_at) values(?,?,now()+interval '30 days') returning id",UUID.class,user,hash(raw));
        if(old!=null)db.update("update auth_sessions set revoked_at=now(),last_used_at=now(),replaced_by_session_id=? where id=?",sid,old);
        cookie(response,"ll_refresh",raw,true,2592000);cookie(response,"ll_csrf",hash("csrf:"+raw),false,2592000);
        Instant now=Instant.now(), expires=now.plusSeconds(600);
        var claims=JwtClaimsSet.builder().issuer("lifeledger").subject(user.toString()).issuedAt(now).expiresAt(expires).claim("sid",sid.toString()).build();
        String access=jwt.encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(),claims)).getTokenValue();
        return data(Map.of("accessToken",access,"tokenType","Bearer","expiresAt",expires,"user",profile(user)));
    }
    void csrf(String raw,String header){
        if(raw==null||header==null||!MessageDigest.isEqual(hash("csrf:"+raw).getBytes(StandardCharsets.US_ASCII),header.getBytes(StandardCharsets.US_ASCII)))
            throw new Failure(403,"FORBIDDEN","Session verification failed.");
    }
    @PostMapping("/auth/refresh") @Transactional
    Object refresh(@CookieValue(value="ll_refresh",required=false) String raw,@RequestHeader(value="X-CSRF-Token",required=false) String header,HttpServletResponse response){
        if(raw==null)throw unauthenticated();csrf(raw,header);
        var rows=db.queryForList("select s.id,s.owner_user_id from auth_sessions s join users u on u.id=s.owner_user_id where s.refresh_token_hash=? and s.revoked_at is null and s.expires_at>now() and u.status='active' for update of s",hash(raw));
        if(rows.isEmpty())throw unauthenticated();
        return session((UUID)rows.getFirst().get("owner_user_id"),(UUID)rows.getFirst().get("id"),response);
    }
    @PostMapping({"/auth/logout","/auth/logout-all"}) @ResponseStatus(HttpStatus.NO_CONTENT)
    void logout(HttpServletRequest request,@AuthenticationPrincipal Jwt principal,@CookieValue(value="ll_refresh",required=false) String raw,@RequestHeader(value="X-CSRF-Token",required=false) String header,HttpServletResponse response){
        csrf(raw,header);
        if(request.getRequestURI().endsWith("logout-all"))db.update("update auth_sessions set revoked_at=now() where owner_user_id=? and revoked_at is null",owner());
        else db.update("update auth_sessions set revoked_at=now() where owner_user_id=? and id=?",owner(),UUID.fromString(principal.getClaimAsString("sid")));
        cookie(response,"ll_refresh","",true,0);cookie(response,"ll_csrf","",false,0);
    }
    @GetMapping("/users/me") Object me(){return data(profile(owner()));}
    @PatchMapping("/users/me") Object rename(@RequestBody Name n){db.update("update users set display_name=?,updated_at=now() where id=?",name(n.displayName()),owner());return me();}
    @GetMapping("/users/me/preferences") Object prefs(){return data(Map.of("timezone",profile(owner()).get("timezone")));}
    @PatchMapping("/users/me/preferences") Object zone(@RequestBody Zone z){
        if(z.timezone()==null||!ZoneId.getAvailableZoneIds().contains(z.timezone()))throw invalid("Choose an IANA timezone.");
        db.update("update users set timezone=?,updated_at=now() where id=?",z.timezone(),owner());return prefs();
    }
    @GetMapping("/auth/sessions") Object sessions(@AuthenticationPrincipal Jwt jwt,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size,@RequestParam org.springframework.util.MultiValueMap<String,String> query){
        ListQuery.validate(query,page,size);
        String ordering=ListQuery.order(query.get("sort"),"created_at desc","createdAt","lastUsedAt","expiresAt");
        var rows=db.queryForList("select id,created_at as \"createdAt\",last_used_at as \"lastUsedAt\",expires_at as \"expiresAt\",revoked_at as \"revokedAt\",id=? as current from auth_sessions where owner_user_id=? order by "+ordering+" limit ? offset ?",UUID.fromString(jwt.getClaimAsString("sid")),owner(),size,(long)page*size);
        return Records.page(rows,page,size,db.queryForObject("select count(*) from auth_sessions where owner_user_id=?",Long.class,owner()));
    }
    @DeleteMapping("/auth/sessions/{id}") @ResponseStatus(HttpStatus.NO_CONTENT)
    void revoke(@PathVariable UUID id,@CookieValue(value="ll_refresh",required=false) String raw,@RequestHeader(value="X-CSRF-Token",required=false) String header){
        csrf(raw,header);if(db.update("update auth_sessions set revoked_at=coalesce(revoked_at,now()) where owner_user_id=? and id=?",owner(),id)==0)throw missing();
    }
    @PostMapping("/auth/forgot-password") @ResponseStatus(HttpStatus.ACCEPTED)
    void forgot(@RequestBody Email e){
        String address=email(e.email());
        if(smtp.isBlank()||sender.isBlank())return;
        var ids=db.queryForList("select id from users where email=? and status='active'",UUID.class,address);
        if(ids.isEmpty())return;
        String raw=token();db.update("insert into password_reset_tokens(owner_user_id,token_hash,expires_at) values(?,?,now()+interval '20 minutes')",ids.getFirst(),hash(raw));
        SimpleMailMessage msg=new SimpleMailMessage();msg.setFrom(sender);msg.setTo(address);msg.setSubject("Reset your LifeLedger password");msg.setText("Open this link within 20 minutes: "+origin+"/#reset="+raw);
        try{mail.getObject().send(msg);}catch(org.springframework.mail.MailException ignored){/* Generic public acknowledgement. Token expires automatically. */}
    }
    @PostMapping("/auth/reset-password") @Transactional @ResponseStatus(HttpStatus.NO_CONTENT)
    void reset(@RequestBody Reset r){
        password(r.newPassword());if(r.token()==null)throw invalid("Invalid reset link.");
        var ids=db.queryForList("update password_reset_tokens set consumed_at=now() where token_hash=? and consumed_at is null and expires_at>now() returning owner_user_id",UUID.class,hash(r.token()));
        if(ids.isEmpty())throw invalid("Invalid or expired reset link.");
        UUID user=ids.getFirst();
        db.update("update users set password_hash=?,updated_at=now() where id=?",passwords.encode(r.newPassword()),user);
        db.update("update auth_sessions set revoked_at=now() where owner_user_id=? and revoked_at is null",user);
    }
    @GetMapping("/health") Object health(){return data(Map.of("status","up"));}
}
