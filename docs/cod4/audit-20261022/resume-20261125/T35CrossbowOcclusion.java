import com.dynasty.client.character.DynastyCharacterModel;
import com.mojang.blaze3d.vertex.PoseStack;
import java.util.Locale;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import org.joml.Matrix4f;

/** Samples the exact guard rig and line clipping without spawning an entity. */
final class T35CrossbowOcclusion {
    public static void main(String[] args) {
        var model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        System.out.println("blocker_x,candidate,blocked,head_yaw_input,head_pitch_input,head_displacement,grips_equal");
        for (double x : new double[] {.5, .89, .91, 1.04}) {
            var start = new Vec3(.5, 1.65, 8);
            var end = new Vec3(.5, 1.65, 12.5);
            var ally = new AABB(x - .3, 0, 9.7, x + .3, 1.95, 10.3);
            boolean candidate = new AABB(start, end).inflate(.2).intersects(ally);
            boolean blocked = candidate && ally.inflate(.1).clip(start, end).isPresent();
            model.pose(0, 0, 40, 0, 0, 0, 0, 0, 0, 0, false);
            model.poseHeldCrossbow();
            var left = grip(model, true);
            var right = grip(model, false);
            var head = model.point("head", 0, -2, -2);
            for (int yaw : new int[] {-40, 0, 40}) {
                for (int pitch : new int[] {-15, 0, 15}) {
                    model.pose(0, 0, 40, yaw, pitch, 0, 0, 0, 0, 0, false);
                    model.poseHeldCrossbow();
                    boolean equal = left.equals(grip(model, true)) && right.equals(grip(model, false));
                    if (!equal) throw new AssertionError("Look changed hands in the model's own frame");
                    float shift = head.distance(model.point("head", 0, -2, -2));
                    System.out.printf(Locale.ROOT, "%.2f,%s,%s,%d,%d,%.8f,%s%n",
                        x, candidate, blocked, yaw, pitch, shift, equal);
                }
            }
        }
    }

    private static Matrix4f grip(DynastyCharacterModel<?> model, boolean left) {
        var stack = new PoseStack();
        model.handTransform(stack, left);
        return new Matrix4f(stack.last().pose());
    }
}
