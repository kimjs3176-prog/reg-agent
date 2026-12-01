// 구형 HWP(바이너리) → HWPX 변환 실행기 — neolord0/hwp2hwpx(Apache-2.0) 라이브러리를 부른다.
// 사용: java -cp <classpath> Hwp2HwpxCli <입력.hwp> <출력.hwpx>
// 빌드: tools/hwp2hwpx/build.sh (정해 둔 커밋을 받아 빌드하고 classpath.txt 를 만든다)
import kr.dogfoot.hwp2hwpx.Hwp2Hwpx;
import kr.dogfoot.hwplib.object.HWPFile;
import kr.dogfoot.hwplib.reader.HWPReader;
import kr.dogfoot.hwpxlib.object.HWPXFile;
import kr.dogfoot.hwpxlib.writer.HWPXWriter;

public class Hwp2HwpxCli {
    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            System.err.println("사용: Hwp2HwpxCli <입력.hwp> <출력.hwpx>");
            System.exit(2);
        }
        HWPFile hwp = HWPReader.fromFile(args[0]);
        HWPXFile hwpx = Hwp2Hwpx.toHWPX(hwp);
        HWPXWriter.toFilepath(hwpx, args[1]);
    }
}
