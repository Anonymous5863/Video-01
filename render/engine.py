import moderngl, numpy as np, math
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
NF = 18  # floats per instance: pos3 size3 rot2 col3 mat4(mat,seed,emit,lit) ext3

COMMON = r"""
float hash(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
float hash3(vec3 p){ return hash(p.xy+p.z*17.17); }
float vnoise(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x), mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x), f.y); }
float fbm3(vec2 p){ float a=.5, s=0.; for(int i=0;i<3;i++){ s+=a*vnoise(p); p=p*2.03+vec2(1.7,9.2); a*=.5;} return s/0.875; }
float fbm(vec2 p){ float a=.5, s=0.; for(int i=0;i<5;i++){ s+=a*vnoise(p); p=p*2.03+vec2(1.7,9.2); a*=.5;} return s; }
"""

VS = r"""
#version 330
in vec3 in_pos; in vec3 in_norm;
in vec3 i_pos; in vec3 i_size; in vec2 i_rot; in vec3 i_col; in vec4 i_mat; in vec3 i_ext;
uniform mat4 u_vp; uniform mat4 u_lvp;
out vec3 v_wpos; out vec3 v_wn; out vec3 v_obj; out vec3 v_on; out vec3 v_col; flat out vec4 v_mat; out vec4 v_lpos; flat out vec3 v_ext; flat out vec3 v_size;
mat3 rotm(vec2 r){ float cy=cos(r.x), sy=sin(r.x), cp=cos(r.y), sp=sin(r.y);
  mat3 Ry=mat3(cy,0.,-sy, 0.,1.,0., sy,0.,cy); mat3 Rx=mat3(1.,0.,0., 0.,cp,sp, 0.,-sp,cp); return Ry*Rx; }
void main(){ mat3 R=rotm(i_rot); vec3 o=in_pos*i_size; vec3 w=R*o+i_pos;
  v_wpos=w; v_obj=o; v_on=in_norm; v_wn=normalize(R*(in_norm/max(i_size,vec3(1e-4)))); v_col=i_col; v_mat=i_mat; v_ext=i_ext; v_size=i_size;
  v_lpos=u_lvp*vec4(w,1.); gl_Position=u_vp*vec4(w,1.);
  float top=i_pos.y+i_size.y;
  if(i_size.y<0.9 && top<0.6 && i_size.x>1.5) gl_Position.z-=(top+0.7)*0.00035*gl_Position.w;
  if(i_mat.x>=90.) gl_Position=vec4(2.,2.,2.,1.); }
"""

SVS = r"""
#version 330
in vec3 in_pos; in vec3 in_norm;
in vec3 i_pos; in vec3 i_size; in vec2 i_rot; in vec3 i_col; in vec4 i_mat; in vec3 i_ext;
uniform mat4 u_lvp;
mat3 rotm(vec2 r){ float cy=cos(r.x), sy=sin(r.x), cp=cos(r.y), sp=sin(r.y);
  mat3 Ry=mat3(cy,0.,-sy, 0.,1.,0., sy,0.,cy); mat3 Rx=mat3(1.,0.,0., 0.,cp,sp, 0.,-sp,cp); return Ry*Rx; }
void main(){ vec3 w=rotm(i_rot)*(in_pos*i_size)+i_pos; if(i_mat.x>=90.) w=vec3(0,-1e5,0); gl_Position=u_lvp*vec4(w,1.); }
"""
SFS = "#version 330\nvoid main(){}"

FS = r"""
#version 330
in vec3 v_wpos; in vec3 v_wn; in vec3 v_obj; in vec3 v_on; in vec3 v_col; flat in vec4 v_mat; in vec4 v_lpos; flat in vec3 v_ext; flat in vec3 v_size;
uniform vec3 u_sundir, u_suncol, u_skycol, u_gndcol, u_fogcol, u_campos;
uniform float u_fogdens, u_foghf, u_lit, u_time, u_aoh, u_aomin, u_wet;
uniform sampler2DShadow u_shadow; uniform sampler2D u_atlas; uniform sampler2D u_map; uniform sampler2D u_map2; uniform float u_mapmix;
uniform int u_nl; uniform vec4 u_lpos[16]; uniform vec4 u_lcol[16];
uniform vec4 u_dust; uniform vec3 u_dustcol;
uniform vec3 u_win1, u_win2; uniform vec4 u_maprect;
out vec4 frag;
""" + COMMON + r"""
float shadowf(){ vec3 p=v_lpos.xyz/v_lpos.w*.5+.5; if(p.x<0.||p.x>1.||p.y<0.||p.y>1.||p.z>1.) return 1.;
  float s=0.; vec2 ts=vec2(1./float(textureSize(u_shadow,0).x)); p.z-=0.0012;
  for(int x=-1;x<=1;x++) for(int y=-1;y<=1;y++) s+=texture(u_shadow, vec3(p.xy+vec2(x,y)*ts*1.2, p.z));
  return s/9.; }
void main(){
  float mat=v_mat.x, seed=v_mat.y, emit=v_mat.z, litm=v_mat.w;
  vec3 n=normalize(v_wn); if(!gl_FrontFacing) n=-n;
  vec3 base=v_col; vec3 em=vec3(0.); float rough=1.; float spec=0.;
  vec3 o=v_obj; vec3 on=v_on;
  if(mat<0.5){ // plain with grime
    float camd=length(v_wpos-u_campos);
    if(camd<600.) base*=(0.62+0.5*fbm3(vec2(v_wpos.x+v_wpos.z, v_wpos.y*0.6)*0.9+seed*10.))*(0.85+0.2*vnoise(v_wpos.xz*3.1));
    else base*=0.85;
  } else if(mat<1.5){ // facade
    if(on.y>0.5){ base*=0.55+0.35*fbm3(v_wpos.xz*0.25+seed*7.); base*=vec3(0.95,0.93,0.9); }
    else if(on.y<-0.5){ base*=0.3; }
    else {
      float u=(abs(on.x)>0.5? o.z: o.x)+v_size.x*3.1*on.x+v_size.z*1.7*on.z; float v=o.y;
      float fh=2.9, ww=1.7+fract(seed*7.3)*1.6; float wf=0.25+0.2*fract(seed*13.7); float wh=0.22+0.12*fract(seed*5.1);
      vec2 cell=vec2(floor(u/ww), floor(v/fh)); vec2 f=vec2(fract(u/ww), fract(v/fh));
      float h=hash(cell+vec2(seed*37.1, seed*11.3)); float h2=hash(cell*1.7+seed*3.3);
      // per-floor paint + grime
      float fl=hash(vec2(cell.y, seed*91.));
      base*=mix(vec3(1.),vec3(0.85,0.9,0.95)+0.15*vec3(fl,fract(fl*7.),fract(fl*13.)),0.5);
      float camd=length(v_wpos-u_campos);
      if(camd<900.){ float streak=vnoise(vec2(u*1.8, v*0.04+seed*5.)); float grime=fbm3(vec2(u*0.15,v*0.12)+seed*3.);
      base*=(0.55+0.5*grime)*(0.8+0.25*streak); } else base*=0.82;
      base*=mix(0.55,1.,smoothstep(0.,0.08,f.y));
      bool groundf = cell.y<1.;
      bool win = (!groundf) && f.x>wf&&f.x<1.-wf&&f.y>wh+0.05&&f.y<0.82 && v<v_size.y-1.0;
      if(groundf && f.y>0.1 && f.y<0.85 && f.x>0.08 && f.x<0.92){ // shopfront
        float shut=0.5+0.5*sin(f.y*40.); base=vec3(0.16,0.165,0.17)*(0.85+0.15*shut);
        if(h<0.35*u_lit*litm*2.){ base=vec3(0.04); em=mix(u_win1,u_win2,h2)*mix(vec3(1.),vec3(1.,0.6,0.4),step(0.5,h2))*0.32*(0.6+0.4*hash(cell+1.3)); }
      }
      if(win){
        vec3 gl=vec3(0.03,0.035,0.04)+u_skycol*0.06;
        float grille = (h2>0.45)? step(0.85,fract((f.x-wf)*16.)) : 0.;
        float on1 = step(h, u_lit*litm);
        vec3 wc = mix(u_win1, u_win2, step(0.55,h2)) * (0.5+1.3*hash(cell+3.1)); if(hash(cell+7.7)<0.06) wc=vec3(0.5,1.6,0.9);
        float curtain = step(0.7, hash(cell+9.9));
        em = on1*wc*(curtain>0.5?0.35:1.0)*(1.0-0.75*min(grille,1.));
        base = mix(gl, vec3(0.08), min(grille,1.)); spec=0.4*(1.-on1);
        // AC unit / box
        if(h2<0.12 && f.y<0.48){ base=vec3(0.55,0.55,0.52)*v_col; em=vec3(0.); }
      }
    }
  } else if(mat<2.5){ // ground
    float g=fbm3(v_wpos.xz*0.15); base*=0.6+0.5*g; spec=u_wet*0.8*smoothstep(0.45,0.6,fbm3(v_wpos.xz*0.3+3.));
  } else if(mat<3.5){ // emissive
    em=base*emit; base*=0.2;
  } else if(mat<4.5){ // water
    float w=fbm(v_wpos.xz*0.04+vec2(u_time*0.05,0.))*0.6+fbm(v_wpos.xz*0.3-u_time*0.1)*0.4;
    n=normalize(vec3((w-0.5)*0.15,1.,(fract(w*3.)-0.5)*0.15));
    base=v_col; spec=1.0;
  } else if(mat<5.5){ // sign from atlas: ext = (u0,v0,du) ; dv=du*size ratio
    vec2 uv; if(abs(on.z)>0.5) uv=vec2(o.x/v_size.x+0.5, 1.-o.y/v_size.y); else uv=vec2(o.z/v_size.z+0.5,1.-o.y/v_size.y);
    if(on.x>0.5||on.z<-0.5) uv.x=1.-uv.x;
    vec2 auv=v_ext.xy+uv*vec2(v_ext.z, v_ext.z*4.0);
    vec3 t=texture(u_atlas, auv).rgb;
    if(abs(on.y)>0.5){ t=v_col*0.2; }
    em=t*emit; base=t*0.3;
  } else if(mat<6.5){ // terrain
    float g=fbm3(v_wpos.xz*0.01); float r=vnoise(v_wpos.xz*0.08);
    base=mix(vec3(0.16,0.2,0.12), vec3(0.32,0.3,0.25), smoothstep(0.55,0.95,1.-n.y+r*0.3));
    base*=0.75+0.4*g; base=mix(base,v_col,0.3);
  } else if(mat<7.5){ // foliage
    base*=0.6+0.6*vnoise(v_wpos.xz*1.3+v_wpos.y*1.7+seed*9.);
  } else if(mat<8.5){ // tile roof
    float s=step(0.5,fract(o.x*3.)); base*=0.7+0.3*s; base*=0.8+0.3*vnoise(v_wpos.xz*0.5);
  } else if(mat<9.5){ // stone blocks
    float bu=(abs(on.x)>0.5? o.z: o.x); float row=floor(o.y/0.6); float bx=fract((bu+row*0.45)/1.1);
    float mortar=step(0.05,bx)*step(0.08,fract(o.y/0.6)); base*=(0.65+0.35*hash(vec2(floor((bu+row*0.45)/1.1),row)))*(0.6+0.4*mortar);
    base*=0.8+0.3*fbm3(v_wpos.xz*0.3+v_wpos.y);
  } else if(mat<10.5){ // map
    vec2 uv=(v_wpos.xz-u_maprect.xy)/u_maprect.zw; vec4 t=mix(texture(u_map, uv),texture(u_map2,uv),u_mapmix);
    base=t.rgb; em=t.rgb*t.a*emit;
  } else if(mat<11.5){ // room interior wall (warm lit interiors)
    float yy=fract(v_wpos.y/2.9); base*=0.8+0.2*vnoise(v_wpos.xz*3.+v_wpos.y);
    em=v_col*emit*(0.35+0.65*smoothstep(0.,1.,yy));
  }
  // lighting
  float sh=shadowf();
  float ndl=max(dot(n,u_sundir),0.);
  vec3 amb=mix(u_gndcol,u_skycol,n.y*0.5+0.5);
  float ao=mix(u_aomin,1.,smoothstep(0.,u_aoh,v_wpos.y));
  vec3 lit=u_suncol*ndl*sh + amb*ao;
  vec3 V=normalize(u_campos-v_wpos);
  for(int i=0;i<16;i++){ if(i>=u_nl) break; vec3 d=u_lpos[i].xyz-v_wpos; float dl=length(d); float r=u_lpos[i].w;
    float att=u_lcol[i].w/(1.+dl*dl*0.6)*smoothstep(r,r*0.3,dl); vec3 L=d/dl;
    lit+=u_lcol[i].rgb*att*(max(dot(n,L),0.)*0.85+0.15);
    if(spec>0.){ vec3 Hh=normalize(L+V); lit+=u_lcol[i].rgb*att*pow(max(dot(n,Hh),0.),40.)*spec*3.; }
  }
  vec3 col=base*lit+em;
  if(spec>0.){ vec3 Hs=normalize(u_sundir+V); col+=u_suncol*sh*pow(max(dot(n,Hs),0.),80.)*spec*2.;
    float fr=pow(1.-max(dot(n,V),0.),4.); col=mix(col, u_fogcol*1.1+u_skycol*0.3, fr*spec*0.7); }
  // fog
  vec3 dv=v_wpos-u_campos; float d=length(dv);
  float hA=max(0.,(v_wpos.y+u_campos.y)*0.5);
  float fa=1.-exp(-d*u_fogdens*exp(-hA*u_foghf));
  float sa=pow(max(dot(dv/d,u_sundir),0.),6.);
  vec3 fc=u_fogcol+u_suncol*0.18*sa;
  col=mix(col,fc,clamp(fa,0.,1.));
  if(u_dust.w>0.){ float dd=length(v_wpos-u_dust.xyz); float da=u_dust.w*smoothstep(u_dust.w*0.+60.,0.,dd);
     float t0=clamp(dot(u_dust.xyz-u_campos,dv/d),0.,d); float dr=length(u_campos+dv/d*t0-u_dust.xyz);
     da=max(da, smoothstep(60.,0.,dr)*0.85); col=mix(col,u_dustcol,clamp(da*u_dust.w,0.,0.95)); }
  frag=vec4(col,d);
}
"""

SKYVS = r"""
#version 330
in vec2 in_xy; out vec2 v_xy; void main(){ v_xy=in_xy; gl_Position=vec4(in_xy,0.999,1.); }
"""
SKYFS = r"""
#version 330
in vec2 v_xy; uniform mat4 u_ivp; uniform vec3 u_campos, u_sundir, u_suncol, u_zenith, u_fogcol; uniform float u_cloud, u_time, u_stars, u_sundisc;
out vec4 frag;
""" + COMMON + r"""
void main(){ vec4 p=u_ivp*vec4(v_xy,1.,1.); vec3 d=normalize(p.xyz/p.w-u_campos);
  float y=d.y; vec3 c=mix(u_fogcol, u_zenith, pow(clamp(y,0.,1.),0.45));
  float s=max(dot(d,u_sundir),0.); c+=u_suncol*(pow(s,8.)*0.35+pow(s,64.)*0.6)+u_suncol*smoothstep(0.9995,0.9998,s)*u_sundisc*8.;
  if(y>0.){ vec2 cp=d.xz/(y+0.08)*2.; float cl=fbm3(cp*0.6+vec2(u_time*0.01,0.)); cl=smoothstep(0.35,0.85,cl)*u_cloud;
    vec3 cc=mix(u_zenith*1.1+u_fogcol*0.3, u_fogcol*1.2+u_suncol*0.3*pow(s,4.), 0.5);
    c=mix(c,cc,cl*smoothstep(0.,0.25,y));
    if(u_stars>0.){ vec2 sp=d.xz/(y+0.3)*300.; float st=step(0.9975,hash(floor(sp))); c+=vec3(st)*u_stars*smoothstep(0.1,0.4,y)*(1.-cl); } }
  else c=u_fogcol;
  frag=vec4(c,20000.); }
"""

QVS = r"""
#version 330
in vec2 in_xy; out vec2 uv; void main(){ uv=in_xy*.5+.5; gl_Position=vec4(in_xy,0.,1.); }
"""
BRIGHT = r"""
#version 330
in vec2 uv; uniform sampler2D t; uniform vec2 px; out vec4 f;
void main(){ vec3 c=vec3(0.); for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++) c+=texture(t,uv+vec2(x,y)*px).rgb; c/=9.;
  float l=max(max(c.r,c.g),c.b); f=vec4(c*smoothstep(0.8,2.5,l),1.); }
"""
BLUR = r"""
#version 330
in vec2 uv; uniform sampler2D t; uniform vec2 dir; out vec4 f;
void main(){ float w[5]=float[](0.227,0.194,0.121,0.054,0.016); vec3 c=texture(t,uv).rgb*w[0];
 for(int i=1;i<5;i++){ c+=texture(t,uv+dir*float(i)).rgb*w[i]; c+=texture(t,uv-dir*float(i)).rgb*w[i]; } f=vec4(c,1.); }
"""
POST = r"""
#version 330
in vec2 uv; uniform sampler2D hdr, b1, b2, ovl, ovl2, dofT; uniform float dof, focus, frange; uniform float ssao, rays; uniform vec2 sunuv; uniform vec3 raycol; uniform float exposure, bloom, grain, vig, sat, fade, time, ovla, ovl2a, rain, ca, contrast;
uniform vec3 lift, gain; out vec4 f;
""" + COMMON + r"""
vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14),0.,1.); }
void main(){ vec2 u=vec2(uv.x,1.-uv.y); vec2 cc=u-0.5; float r2=dot(cc,cc);
  vec3 c; c.r=texture(hdr,u-cc*ca*r2).r; c.g=texture(hdr,u).g; c.b=texture(hdr,u+cc*ca*r2).b;
  if(ssao>0.){ float dc=texture(hdr,u).a; float occ=0.; float rad=clamp(5.0/max(dc,0.5),0.002,0.03);
    for(int i=0;i<16;i++){ float a=float(i)*2.39996+hash(u*997.)*6.283; float r=rad*(0.25+0.75*fract(float(i)*0.618+hash(u*311.)));
      vec2 o=vec2(cos(a),sin(a)*1.7778)*r; float ds=texture(hdr,u+o).a; float dz=dc-ds;
      occ+=smoothstep(0.02*dc,0.25*dc+0.3,dz)*(1.-smoothstep(0.6*dc+2.,1.2*dc+6.,dz)); }
    occ/=16.; c*=1.-ssao*occ; }
  if(rays>0.){ vec2 dlt=(sunuv-u)/48.; vec2 p=u; float il=1.; vec3 acc=vec3(0.);
    for(int i=0;i<48;i++){ p+=dlt; vec4 s=texture(hdr,clamp(p,0.,1.)); float sky=step(5000.,s.a); acc+=sky*min(s.rgb,vec3(4.))*il; il*=0.965; }
    c+=acc/48.*rays*raycol; }
  if(dof>0.){ float dd=texture(hdr,u).a; float coc=clamp(abs(dd-focus)/(max(dd,0.1)*frange),0.,1.)*dof; c=mix(c,texture(dofT,u).rgb,coc); }
  c+=(texture(b1,u).rgb*0.6+texture(b2,u).rgb*0.8)*bloom;
  if(rain>0.){ vec2 p=u*vec2(220.,3.5)+vec2(u.y*18.,time*-9.); vec2 i=floor(p); float h=hash(i); vec2 fr=fract(p);
     float s=smoothstep(0.035,0.,abs(fr.x-h))*smoothstep(0.,0.3,fr.y)*smoothstep(1.,0.6,fr.y)*step(0.75,hash(i+3.1));
     c+=vec3(0.6,0.65,0.7)*s*rain; }
  c*=exposure; c=aces(c);
  float l=dot(c,vec3(0.2126,0.7152,0.0722)); c=mix(vec3(l),c,sat);
  c=c*gain+lift*(1.-c); c=mix(c, c*c*(3.-2.*c), contrast);
  c*=1.-vig*smoothstep(0.15,0.85,r2*2.2);
  vec4 o=texture(ovl,uv); c=mix(c,o.rgb,o.a*ovla);
  vec4 o2=texture(ovl2,uv); c=mix(c,o2.rgb,o2.a*ovl2a);
  c+=(hash(u*vec2(1920.,1080.)+fract(time*7.13)*100.)-0.5)*grain;
  c*=fade;
  f=vec4(pow(clamp(c,0.,1.),vec3(1./1.0)),1.); }
"""

FXAA = r"""
#version 330
in vec2 uv; uniform sampler2D t; uniform vec2 px; out vec4 f;
float lu(vec3 c){ return dot(c,vec3(0.299,0.587,0.114)); }
void main(){ vec3 cM=texture(t,uv).rgb; float lM=lu(cM);
  float lN=lu(texture(t,uv+vec2(0,px.y)).rgb), lS=lu(texture(t,uv-vec2(0,px.y)).rgb), lE=lu(texture(t,uv+vec2(px.x,0)).rgb), lW=lu(texture(t,uv-vec2(px.x,0)).rgb);
  float mn=min(lM,min(min(lN,lS),min(lE,lW))), mx=max(lM,max(max(lN,lS),max(lE,lW)));
  if(mx-mn<max(0.04,mx*0.12)){ f=vec4(cM,1.); return; }
  float lNW=lu(texture(t,uv+vec2(-px.x,px.y)).rgb), lNE=lu(texture(t,uv+px).rgb), lSW=lu(texture(t,uv-px).rgb), lSE=lu(texture(t,uv+vec2(px.x,-px.y)).rgb);
  vec2 dir=vec2(-((lNW+lNE)-(lSW+lSE)), ((lNW+lSW)-(lNE+lSE)));
  float red=max((lNW+lNE+lSW+lSE)*0.03125,1./128.); float rc=1./(min(abs(dir.x),abs(dir.y))+red);
  dir=clamp(dir*rc,-8.,8.)*px;
  vec3 a=0.5*(texture(t,uv+dir*(1./3.-.5)).rgb+texture(t,uv+dir*(2./3.-.5)).rgb);
  vec3 b=a*0.5+0.25*(texture(t,uv-dir*0.5).rgb+texture(t,uv+dir*0.5).rgb);
  float lb=lu(b); f=vec4((lb<mn||lb>mx)?a:b,1.); }
"""

def mesh_cube():
    P=[];N=[]
    faces=[((1,0,0),[(0.5,0,-0.5),(0.5,1,-0.5),(0.5,1,0.5),(0.5,0,0.5)]),
           ((-1,0,0),[(-0.5,0,0.5),(-0.5,1,0.5),(-0.5,1,-0.5),(-0.5,0,-0.5)]),
           ((0,1,0),[(-0.5,1,-0.5),(-0.5,1,0.5),(0.5,1,0.5),(0.5,1,-0.5)]),
           ((0,-1,0),[(-0.5,0,0.5),(-0.5,0,-0.5),(0.5,0,-0.5),(0.5,0,0.5)]),
           ((0,0,1),[(0.5,0,0.5),(0.5,1,0.5),(-0.5,1,0.5),(-0.5,0,0.5)]),
           ((0,0,-1),[(-0.5,0,-0.5),(-0.5,1,-0.5),(0.5,1,-0.5),(0.5,0,-0.5)])]
    for n,v in faces:
        for i in (0,1,2,0,2,3): P.append(v[i]); N.append(n)
    return np.array(P,'f4'),np.array(N,'f4')

def mesh_cyl(seg=9):
    P=[];N=[]
    for i in range(seg):
        a0=2*math.pi*i/seg; a1=2*math.pi*(i+1)/seg
        p0=(0.5*math.cos(a0),0.5*math.sin(a0)); p1=(0.5*math.cos(a1),0.5*math.sin(a1))
        n0=(math.cos(a0),0,math.sin(a0)); n1=(math.cos(a1),0,math.sin(a1))
        quad=[((p0[0],0,p0[1]),n0),((p0[0],1,p0[1]),n0),((p1[0],1,p1[1]),n1),((p1[0],0,p1[1]),n1)]
        for k in (0,2,1,0,3,2): P.append(quad[k][0]); N.append(quad[k][1])
        P+= [(0,1,0),(p1[0],1,p1[1]),(p0[0],1,p0[1])]; N+=[(0,1,0)]*3
        P+= [(0,0,0),(p0[0],0,p0[1]),(p1[0],0,p1[1])]; N+=[(0,-1,0)]*3
    return np.array(P,'f4'),np.array(N,'f4')

def mesh_sphere(a=12,b=8):
    P=[];N=[]
    def pt(i,j):
        th=math.pi*j/b; ph=2*math.pi*i/a
        n=(math.sin(th)*math.cos(ph),math.cos(th),math.sin(th)*math.sin(ph))
        return (n[0]*0.5,n[1]*0.5+0.5,n[2]*0.5),n
    for i in range(a):
        for j in range(b):
            q=[pt(i,j),pt(i+1,j),pt(i+1,j+1),pt(i,j+1)]
            for k in (0,1,2,0,2,3): P.append(q[k][0]); N.append(q[k][1])
    return np.array(P,'f4'),np.array(N,'f4')

def mesh_prism():  # gable roof: ridge along x, base y=0..1
    v=[(-0.5,0,-0.5),(0.5,0,-0.5),(0.5,1,0),(-0.5,1,0),(-0.5,0,0.5),(0.5,0,0.5)]
    P=[];N=[]
    def tri(a,b,c):
        A,B,C=np.array(v[a]),np.array(v[b]),np.array(v[c]); n=np.cross(B-A,C-A); n/=np.linalg.norm(n)
        for x in (A,B,C): P.append(x); N.append(n)
    tri(0,3,2);tri(0,2,1);tri(4,5,2);tri(4,2,3);tri(1,2,5);tri(0,4,3);tri(0,1,5);tri(0,5,4)
    return np.array(P,'f4'),np.array(N,'f4')

def mesh_cone(seg=10):
    P=[];N=[]
    for i in range(seg):
        a0=2*math.pi*i/seg; a1=2*math.pi*(i+1)/seg
        A=(0.5*math.cos(a0),0,0.5*math.sin(a0)); B=(0.5*math.cos(a1),0,0.5*math.sin(a1)); C=(0,1,0)
        n=np.cross(np.array(C)-A, np.array(B)-A); n/=np.linalg.norm(n)
        P+=[A,C,B]; N+=[n,n,n]
    return np.array(P,'f4'),np.array(N,'f4')

def mesh_grid(hf, x0,z0,sx,sz):
    """terrain from heightfield (ny,nx)"""
    ny,nx=hf.shape
    xs=x0+np.arange(nx)*sx; zs=z0+np.arange(ny)*sz
    X,Z=np.meshgrid(xs,zs)
    gy,gx=np.gradient(hf,sz,sx)
    Nn=np.dstack([-gx,np.ones_like(hf),-gy]); Nn/=np.linalg.norm(Nn,axis=2,keepdims=True)
    V=np.dstack([X,hf,Z])
    idx=[]
    for (a,b) in [((0,0),(0,1)),]: pass
    i0=V[:-1,:-1];i1=V[:-1,1:];i2=V[1:,1:];i3=V[1:,:-1]
    n0=Nn[:-1,:-1];n1=Nn[:-1,1:];n2=Nn[1:,1:];n3=Nn[1:,:-1]
    P=np.stack([i0,i2,i1,i0,i3,i2],axis=2).reshape(-1,3)
    N=np.stack([n0,n2,n1,n0,n3,n2],axis=2).reshape(-1,3)
    return P.astype('f4'),N.astype('f4')

def perspective(fov,aspect,near,far):
    f=1/math.tan(math.radians(fov)/2)
    return np.array([[f/aspect,0,0,0],[0,f,0,0],[0,0,(far+near)/(near-far),2*far*near/(near-far)],[0,0,-1,0]],'f4')
def lookat(eye,tgt,up=(0,1,0)):
    eye=np.array(eye,'f4');tgt=np.array(tgt,'f4');up=np.array(up,'f4')
    f=tgt-eye;f/=np.linalg.norm(f);s=np.cross(f,up);s/=np.linalg.norm(s);u=np.cross(s,f)
    m=np.eye(4,dtype='f4');m[0,:3]=s;m[1,:3]=u;m[2,:3]=-f;m[0,3]=-s@eye;m[1,3]=-u@eye;m[2,3]=f@eye
    return m
def ortho(l,r,b,t,n,f):
    m=np.eye(4,dtype='f4');m[0,0]=2/(r-l);m[1,1]=2/(t-b);m[2,2]=-2/(f-n);m[0,3]=-(r+l)/(r-l);m[1,3]=-(t+b)/(t-b);m[2,3]=-(f+n)/(f-n);return m

def inst(pos,size,col,mat=0,seed=None,emit=0,lit=1,rot=(0,0),ext=(0,0,0)):
    if seed is None: seed=float(abs(math.sin(size[0]*12.9898+size[1]*78.233+size[2]*37.719+col[0]*4.1+col[1]*7.3+col[2]*9.7)*43758.5453)%1.0)
    return [*pos,*size,*rot,*col,mat,seed,emit,lit,*ext]

class Renderer:
    def __init__(s, w=W, h=H, samples=4):
        s.w,s.h=w,h
        s.ctx=moderngl.create_standalone_context(backend='egl')
        c=s.ctx
        s.prog=c.program(vertex_shader=VS,fragment_shader=FS)
        s.sprog=c.program(vertex_shader=SVS,fragment_shader=SFS)
        s.sky=c.program(vertex_shader=SKYVS,fragment_shader=SKYFS)
        s.bright=c.program(vertex_shader=QVS,fragment_shader=BRIGHT)
        s.blur=c.program(vertex_shader=QVS,fragment_shader=BLUR)
        s.post=c.program(vertex_shader=QVS,fragment_shader=POST)
        s.fxaa=c.program(vertex_shader=QVS,fragment_shader=FXAA)
        tri=c.buffer(np.array([-1,-1,3,-1,-1,3],'f4'))
        s.qvao={p:c.vertex_array(prog,[(tri,'2f','in_xy')]) for p,prog in [('sky',s.sky),('bright',s.bright),('blur',s.blur),('post',s.post),('fxaa',s.fxaa)]}
        s.meshes={}
        for name,(P,N) in {'cube':mesh_cube(),'cyl':mesh_cyl(),'sphere':mesh_sphere(),'prism':mesh_prism(),'cone':mesh_cone()}.items():
            s.add_mesh(name,P,N); s.meshes[name+'_d']=s.meshes[name]
        # shadow
        SM=int(__import__('os').environ.get('SHADOW',2048)); s.SM=SM
        s.shadow_tex=c.depth_texture((SM,SM)); s.shadow_tex.compare_func='<='; s.shadow_tex.filter=(moderngl.LINEAR,moderngl.LINEAR)
        s.shadow_fbo=c.framebuffer(depth_attachment=s.shadow_tex)
        # hdr msaa
        s.samples=samples
        if samples: s.msaa_c=c.renderbuffer((w,h),4,samples=samples,dtype='f2'); s.msaa_d=c.depth_renderbuffer((w,h),samples=samples); s.msaa=c.framebuffer([s.msaa_c],s.msaa_d)
        s.hdr_t=c.texture((w,h),4,dtype='f2'); s.hdr_t.filter=(moderngl.LINEAR,moderngl.LINEAR); s.hdr_t.repeat_x=False; s.hdr_t.repeat_y=False
        s.hdr_d=c.depth_renderbuffer((w,h)); s.hdr=c.framebuffer([s.hdr_t],s.hdr_d)
        if not samples: s.msaa=s.hdr
        def tex(sz):
            t=c.texture(sz,4,dtype='f2'); t.filter=(moderngl.LINEAR,moderngl.LINEAR); t.repeat_x=False; t.repeat_y=False; return t,c.framebuffer([t])
        s.b1a,s.b1af=tex((w//4,h//4)); s.b1b,s.b1bf=tex((w//4,h//4))
        s.b2a,s.b2af=tex((w//16,h//16)); s.b2b,s.b2bf=tex((w//16,h//16))
        s.da,s.daf=tex((w//2,h//2)); s.db,s.dbf=tex((w//2,h//2))
        s.ldr_t=c.texture((w,h),3); s.ldr_t.filter=(moderngl.LINEAR,moderngl.LINEAR); s.ldr_t.repeat_x=False; s.ldr_t.repeat_y=False; s.ldr=c.framebuffer([s.ldr_t])
        s.out_t=c.texture((w,h),3); s.out=c.framebuffer([s.out_t]); s.shadow_key=None
        s.atlas=c.texture((4,4),3,bytes(48)); s.map=c.texture((4,4),4,bytes(64)); s.map2=c.texture((4,4),4,bytes(64))
        s.ovl=c.texture((w,h),4,bytes(w*h*4)); s.ovl2=c.texture((w,h),4,bytes(w*h*4))
        s.inst_bufs={}; s.vaos=[]; s.scene_ver=0
    def add_mesh(s,name,P,N):
        c=s.ctx; vb=c.buffer(np.hstack([P,N]).astype('f4').tobytes())
        s.meshes[name]=(vb,len(P))
    def set_atlas(s,img):
        s.atlas=s.ctx.texture(img.size,3,img.convert('RGB').tobytes()); s.atlas.build_mipmaps(); s.atlas.filter=(moderngl.LINEAR_MIPMAP_LINEAR,moderngl.LINEAR)
    def set_map(s,img,img2=None):
        def mk(im):
            t=s.ctx.texture(im.size,4,im.convert('RGBA').tobytes()); t.build_mipmaps(); t.filter=(moderngl.LINEAR_MIPMAP_LINEAR,moderngl.LINEAR); t.anisotropy=8; return t
        s.map=mk(img); s.map2=mk(img2 if img2 is not None else img)
    def set_overlay(s,img,slot=0):
        t=s.ovl if slot==0 else s.ovl2
        if img is None: t.write(bytes(s.w*s.h*4))
        else: t.write(img.convert('RGBA').tobytes())
    def set_scene(s,groups):
        """groups: dict mesh->np.array (N,NF)"""
        c=s.ctx
        for g in getattr(s,'vaos',[]):
            for o in g[:2]: o.release()
            g[4].release(); g[6].release()
        s.vaos=[]; s.data={}; s.full_counts={}
        s.scene_ver=getattr(s,'scene_ver',0)+1
        for name,arr in groups.items():
            if arr is None: continue
            arr=np.ascontiguousarray(np.asarray(arr,'f4').reshape(-1,NF))
            if len(arr)==0 and not name.endswith('_d'): continue
            s.data[name]=arr
            vb,n=s.meshes[name]
            full=c.buffer(reserve=max(arr.nbytes,NF*4*64)); view=c.buffer(reserve=max(arr.nbytes,NF*4*64))
            if len(arr): full.write(arr.tobytes())
            fmtv=[(vb,'3f 3f','in_pos','in_norm'),(view,'3f 3f 2f 3f 4f 3f/i','i_pos','i_size','i_rot','i_col','i_mat','i_ext')]
            fmtf=[(vb,'3f 3f','in_pos','in_norm'),(full,'3f 3f 2f 3f 4f 3f/i','i_pos','i_size','i_rot','i_col','i_mat','i_ext')]
            vao=c.vertex_array(s.prog,fmtv,skip_errors=True); svao=c.vertex_array(s.sprog,fmtf,skip_errors=True)
            s.vaos.append([vao,svao,n,len(arr),full,name,view,vb])
            s.full_counts[name]=len(arr)
    def update_group(s,name,arr,shadow_dirty=True):
        arr=np.ascontiguousarray(np.asarray(arr,'f4').reshape(-1,NF)); s.data[name]=arr
        for g in s.vaos:
            if g[5]==name:
                if arr.nbytes>g[4].size: g[4].orphan(arr.nbytes); g[6].orphan(arr.nbytes)
                if len(arr): g[4].write(arr.tobytes())
                g[3]=len(arr); s.full_counts[name]=len(arr)
        if shadow_dirty: s.scene_ver+=1
    def _cull(s,vp,eye):
        Mt=vp
        planes=np.array([Mt[3]+Mt[0],Mt[3]-Mt[0],Mt[3]+Mt[1],Mt[3]-Mt[1],Mt[3]+Mt[2],Mt[3]-Mt[2]],'f4')
        planes/=np.linalg.norm(planes[:,:3],axis=1,keepdims=True)
        for g in s.vaos:
            arr=s.data[g[5]]
            if len(arr)==0: g[3]=0; continue
            if g[5]=='terrain' or len(arr)<8:
                g[6].write(arr.tobytes()); g[3]=len(arr); continue
            pos=arr[:,0:3].copy(); size=arr[:,3:6]
            pos[:,1]+=size[:,1]*0.5
            rad=np.linalg.norm(size,axis=1)*0.5*np.where(np.abs(arr[:,7])>1e-3,2.0,1.0)
            d=pos@planes[:,:3].T+planes[:,3]
            vis=np.all(d>-rad[:,None],axis=1)&(arr[:,11]<90)
            sub=arr[vis]
            if len(sub):
                dist=np.linalg.norm(sub[:,0:3]-eye,axis=1); sub=sub[np.argsort(dist)]
                g[6].write(np.ascontiguousarray(sub).tobytes())
            g[3]=len(sub)
    def render(s,cam,env,t=0.0,lights=(),post=None):
        c=s.ctx; P=env
        eye=np.array(cam['eye'],'f4'); tgt=np.array(cam['tgt'],'f4')
        near=cam.get('near',min(max(0.05,abs(float(eye[1]))*0.02),8.0)); proj=perspective(cam.get('fov',45),s.w/s.h,near,cam.get('far',7000))
        view=lookat(eye,tgt,cam.get('up',(0,1,0)))
        vp=proj@view
        sund=np.array(P['sundir'],'f4'); sund/=np.linalg.norm(sund)
        sc=np.array(P.get('shadow_center',tgt),'f4'); sr=P.get('shadow_radius',300)
        lv=lookat(sc+sund*2000,sc,(0,1,0) if abs(sund[1])<0.99 else (1,0,0))
        lp=ortho(-sr,sr,-sr,sr,10,4000); lvp=lp@lv
        # shadow
        c.enable(moderngl.DEPTH_TEST); c.disable(moderngl.CULL_FACE)
        key=(P.get('shadow_key',None), tuple(np.round(lvp.ravel(),4)), P.get('shadows',True), s.scene_ver)
        if key!=s.shadow_key or key[0] is None:
            s.shadow_fbo.use(); s.shadow_fbo.clear(depth=1.0)
            s.sprog['u_lvp'].write(lvp.T.tobytes())
            if P.get('shadows',True):
                for g in s.vaos:
                    if s.full_counts.get(g[5],0): g[1].render(moderngl.TRIANGLES,vertices=g[2],instances=s.full_counts[g[5]])
            s.shadow_key=key
        # main
        s.msaa.use(); s.msaa.clear(0,0,0,1,depth=1.0)
        c.disable(moderngl.DEPTH_TEST)
        sk=s.sky; sk['u_ivp'].write(np.linalg.inv(vp).T.astype('f4').tobytes())
        for k,v in [('u_campos',eye),('u_sundir',sund),('u_suncol',P['suncol']),('u_zenith',P['zenith']),('u_fogcol',P['fogcol'])]: sk[k].value=tuple(map(float,v))
        sk['u_cloud'].value=P.get('cloud',0.5); sk['u_time'].value=t; sk['u_stars'].value=P.get('stars',0.); sk['u_sundisc'].value=P.get('sundisc',1.)
        s.qvao['sky'].render(moderngl.TRIANGLES,vertices=3)
        c.enable(moderngl.DEPTH_TEST)
        pr=s.prog
        pr['u_vp'].write(vp.T.tobytes()); pr['u_lvp'].write(lvp.T.tobytes())
        for k in ['sundir','suncol','skycol','gndcol','fogcol']:
            v=sund if k=='sundir' else P[k]; pr['u_'+k].value=tuple(map(float,v))
        pr['u_campos'].value=tuple(map(float,eye))
        pr['u_fogdens'].value=P['fogdens']; pr['u_foghf'].value=P.get('foghf',0.01); pr['u_lit'].value=P.get('lit',0.5); pr['u_time'].value=t
        pr['u_aoh'].value=P.get('aoh',30.); pr['u_aomin'].value=P.get('aomin',0.4); pr['u_wet'].value=P.get('wet',0.)
        pr['u_win1'].value=tuple(P.get('win1',(2.2,1.5,0.7))); pr['u_win2'].value=tuple(P.get('win2',(1.3,1.8,1.9)))
        d=P.get('dust',(0,0,0,0)); pr['u_dust'].value=tuple(map(float,d)); pr['u_dustcol'].value=tuple(P.get('dustcol',(0.5,0.48,0.45)))
        pr['u_maprect'].value=tuple(P.get('maprect',(0,0,1,1)))
        L=list(lights)[:16]; pr['u_nl'].value=len(L)
        if L:
            lp_=np.zeros((16,4),'f4'); lc_=np.zeros((16,4),'f4')
            for i,(pos,rad,col,inten) in enumerate(L): lp_[i]=[*pos,rad]; lc_[i]=[*col,inten]
            pr['u_lpos'].write(lp_.tobytes()); pr['u_lcol'].write(lc_.tobytes())
        s.shadow_tex.use(0); pr['u_shadow'].value=0; s.atlas.use(1); pr['u_atlas'].value=1; s.map.use(2); pr['u_map'].value=2; s.map2.use(5); pr['u_map2'].value=5; pr['u_mapmix'].value=P.get('mapmix',0.)
        s._cull(vp,eye)
        for g in s.vaos:
            if g[3]>0: g[0].render(moderngl.TRIANGLES,vertices=g[2],instances=g[3])
        c.disable(moderngl.DEPTH_TEST)
        if s.samples: c.copy_framebuffer(s.hdr,s.msaa)
        # bloom
        po=post or {}
        s.b1af.use(); s.hdr_t.use(0); s.bright['t'].value=0; s.bright['px'].value=(1/s.w*2,1/s.h*2); s.qvao['bright'].render(vertices=3)
        for (a,af,b,bf,sz) in [(s.b1a,s.b1af,s.b1b,s.b1bf,(s.w//4,s.h//4))]:
            for _ in range(2):
                bf.use(); a.use(0); s.blur['t'].value=0; s.blur['dir'].value=(1.6/sz[0],0); s.qvao['blur'].render(vertices=3)
                af.use(); b.use(0); s.blur['dir'].value=(0,1.6/sz[1]); s.qvao['blur'].render(vertices=3)
        s.b2af.use(); s.b1a.use(0); s.blur['t'].value=0; s.blur['dir'].value=(0,0); s.qvao['blur'].render(vertices=3)
        sz=(s.w//16,s.h//16)
        for _ in range(2):
            s.b2bf.use(); s.b2a.use(0); s.blur['dir'].value=(1.5/sz[0],0); s.qvao['blur'].render(vertices=3)
            s.b2af.use(); s.b2b.use(0); s.blur['dir'].value=(0,1.5/sz[1]); s.qvao['blur'].render(vertices=3)
        sp4=vp@np.array([*(eye+sund*3000.0),1.0],'f4')
        sunuv=(float(sp4[0]/sp4[3]*0.5+0.5),float(sp4[1]/sp4[3]*0.5+0.5)) if sp4[3]>0 else (-5.0,-5.0)
        po2=dict(P.get('post',{})); po2.update(po)
        if po2.get('dof',0)>0:
            s.daf.use(); s.hdr_t.use(0); s.blur['t'].value=0; s.blur['dir'].value=(0,0); s.qvao['blur'].render(vertices=3)
            for _ in range(2):
                s.dbf.use(); s.da.use(0); s.blur['dir'].value=(1.8/(s.w//2),0); s.qvao['blur'].render(vertices=3)
                s.daf.use(); s.db.use(0); s.blur['dir'].value=(0,1.8/(s.h//2)); s.qvao['blur'].render(vertices=3)
        s.ldr.use(); pp=s.post
        s.hdr_t.use(0); s.b1a.use(1); s.b2a.use(2); s.ovl.use(3); s.ovl2.use(4); s.da.use(6)
        for k,v in [('hdr',0),('b1',1),('b2',2),('ovl',3),('ovl2',4),('dofT',6)]: pp[k].value=v
        defaults=dict(ssao=0.0,rays=0.0,sunuv=(0.5,0.5),raycol=(1.0,0.9,0.75),dof=0.0,focus=10.0,frange=0.5,exposure=1.0,bloom=0.6,grain=0.022,vig=0.55,sat=0.85,fade=1.0,ovla=0.,ovl2a=0.,rain=0.,ca=0.012,contrast=0.15,lift=(0.012,0.016,0.022),gain=(1.0,0.99,0.97))
        defaults['sunuv']=sunuv
        defaults.update(P.get('post',{})); defaults.update(po)
        for k,v in defaults.items():
            pp[k].value=tuple(v) if isinstance(v,(tuple,list)) else float(v)
        pp['time'].value=t
        s.qvao['post'].render(vertices=3)
        s.out.use(); s.ldr_t.use(0); s.fxaa['t'].value=0; s.fxaa['px'].value=(1/s.w,1/s.h); s.qvao['fxaa'].render(vertices=3)
        return s.out.read(components=3)
