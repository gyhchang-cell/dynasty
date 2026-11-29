import com.dynasty.client.character.DynastyCharacterModel;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import java.util.Locale;
import org.joml.Vector3f;

/** Uses actual GUARD joints with the standing adult renderer transform. */
final class T35WorldGrip {
    public static void main(String[] args) {
        var model = new DynastyCharacterModel<>(DynastyCharacterModel.Role.GUARD);
        System.out.println("mode,body_yaw,relative_head_yaw,attack,side,grip_x,grip_y,grip_z,item_up_x,item_up_y,item_up_z");
        for (String mode : new String[] {"crossbow", "sword_shield"}) {
            for (int yaw : new int[] {-90, -45, 0, 45, 90}) {
                for (int head : new int[] {-40, 0, 40}) {
                    for (float attack : new float[] {0, .25f, .5f, .75f, .99f}) {
                        model.pose(0, 0, 40, head, 0, attack, 0, 0, 0, 0, false);
                        if (mode.equals("crossbow")) model.poseHeldCrossbow();
                        for (boolean left : new boolean[] {false, true}) {
                            var stack = new PoseStack();
                            stack.mulPose(Axis.YP.rotationDegrees(180 - yaw));
                            stack.scale(-1, -1, 1);
                            stack.translate(0, -1.501f, 0);
                            model.handTransform(stack, left);
                            var grip = stack.last().pose().transformPosition(new Vector3f());
                            stack.mulPose(Axis.XP.rotationDegrees(-90));
                            stack.mulPose(Axis.YP.rotationDegrees(180));
                            var basis = stack.last().pose().transformDirection(new Vector3f(0, 1, 0));
                            System.out.printf(Locale.ROOT,
                                "%s,%d,%d,%.2f,%s,%.8f,%.8f,%.8f,%.8f,%.8f,%.8f%n",
                                mode, yaw, head, attack, left ? "left" : "right",
                                grip.x, grip.y, grip.z, basis.x, basis.y, basis.z);
                        }
                    }
                }
            }
        }
    }
}
