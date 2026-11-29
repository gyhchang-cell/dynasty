import com.dynasty.client.character.DynastyCharacterModel;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import java.util.Locale;
import net.minecraft.util.Mth;
import org.joml.Vector3f;

/** Applies the inspected stationary-body rules to injected head yaw and actual model transforms. */
final class T35SettledFacing {
    public static void main(String[] args) {
        System.out.println("case,age,head_yaw,body_yaw,render_body_yaw,grip_x,grip_y,grip_z,foot_x,foot_y,foot_z");
        sample("small_turn", 0, 32);
        sample("large_turn", 0, 110);
        sample("wrapped_turn", 170, -150);
    }

    private static void sample(String name, float start, float headTarget) {
        var model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        float body = start;
        for (int age = -1; age <= 22; age++) {
            float head = age < 0 ? start : headTarget;
            float previous = body;
            if (age == 0 || age > 10) {
                float window = 75 * (1 - Mth.clamp((age - 10) / 10f, 0, 1));
                body = Mth.rotateIfNecessary(body, head, window);
            }
            float renderBody = Mth.rotLerp(.5f, previous, body);
            model.pose(0, 0, 40.5f, Mth.wrapDegrees(head - renderBody), 0, 0, 0, 0, 0, 0, false);
            var frame = new PoseStack();
            frame.mulPose(Axis.YP.rotationDegrees(180 - renderBody));
            frame.scale(-1, -1, 1);
            frame.translate(0, -1.501f, 0);
            var foot = frame.last().pose().transformPosition(model.point("right_foot", 0, 1.95f, 0));
            model.handTransform(frame, false);
            var grip = frame.last().pose().transformPosition(new Vector3f());
            System.out.printf(Locale.ROOT, "%s,%d,%.4f,%.4f,%.4f,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f%n",
                name, age, head, body, renderBody, grip.x, grip.y, grip.z, foot.x, foot.y, foot.z);
        }
    }
}
