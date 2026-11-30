import subprocess, sys
# giant.py SRC OUT FROM TO HOLD "s1-e1,s2-e2"  (regions in clip-local seconds)
src,out,fr,to,hold,regs=sys.argv[1:7]; fr,to,hold=float(fr),float(to),float(hold)
regs=[tuple(map(float,r.split('-'))) for r in regs.split(',')]
dur=to-fr+hold
n=len(regs)
f=[f"[0:a]aresample=48000,apad=pad_dur={hold},asplit={n+1}[d0]" + ''.join(f"[w{i}]" for i in range(n))]
mute=','.join(f"volume=0:enable='between(t,{s},{e})'" for s,e in regs)
f.append(f"[d0]{mute}[dry]")
for i,(s,e) in enumerate(regs):
    D=e-s
    f.append(f"[w{i}]atrim={s}:{e},asetpts=PTS-STARTPTS,rubberband=pitch=0.6:formant=shifted,lowshelf=g=6:f=150,"
             f"afade=t=in:d=0.03,afade=t=out:st={D-0.05:.3f}:d=0.05,apad=pad_dur=2.5,"
             f"aecho=0.8:0.85:60|140|260|420|650:0.55|0.42|0.3|0.2|0.12,volume=1.5,adelay={int(s*1000)}:all=1[g{i}]")
f.append("[dry]"+''.join(f"[g{i}]" for i in range(n))+f"amix=inputs={n+1}:normalize=0:duration=first,atrim=0:{dur},afade=t=out:st={dur-0.6}:d=0.6,alimiter=limit=0.95[a]")
f.append(f"[0:v]tpad=stop_mode=clone:stop_duration={hold}[v]")
subprocess.run(["ffmpeg","-v","error","-y","-ss",str(fr),"-to",str(to),"-i",src,"-filter_complex",";".join(f),
  "-map","[v]","-map","[a]","-c:v","libx264","-crf","18","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k",out],check=True)
